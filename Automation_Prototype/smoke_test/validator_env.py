"""
Env-Aware Smoke Test Runner — QA2 / PROD
=========================================
Wraps validator.py logic but parameterized for QA2 or PROD via CLI flag.

Usage:
    python validator_env.py qa2
    python validator_env.py prod
"""

import os
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ---------------------------------------------------------------------------
# Env config
# ---------------------------------------------------------------------------
ENV = (sys.argv[1] if len(sys.argv) > 1 else "qa2").lower()
if ENV not in ("qa1", "qa2", "prod"):
    print(f"ERROR: env must be 'qa1', 'qa2' or 'prod', got '{ENV}'")
    sys.exit(1)

ENV_CONFIG = {
    "qa1": {
        "url": "https://pulse.example.internal",
        "session_dir_name": "session_data",  # original QA1 session dir
        "username": None,  # taken from .env
        "password": None,  # taken from .env
    },
    "qa2": {
        "url": "https://pulse.example.internal",
        "session_dir_name": "session_data_qa2",
        "username": None,
        "password": None,
    },
    "prod": {
        "url": "https://pulse.example.internal",
        "session_dir_name": "session_data_prod",
        "username": os.getenv("PROD_APP_USERNAME") or os.getenv("APP_USERNAME", ""),
        "password": os.getenv("PROD_APP_PASSWORD") or os.getenv("APP_PASSWORD", ""),
    },
}

CFG = ENV_CONFIG[ENV]

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR.parent / ".env")

APP_URL = CFG["url"]
if ENV == "prod":
    USERNAME = os.getenv("PROD_APP_USERNAME") or os.getenv("APP_USERNAME")
    PASSWORD = os.getenv("PROD_APP_PASSWORD") or os.getenv("APP_PASSWORD")
else:
    USERNAME = CFG["username"] or os.getenv("APP_USERNAME")
    PASSWORD = CFG["password"] or os.getenv("APP_PASSWORD")

SESSION_DIR = BASE_DIR.parent / CFG["session_dir_name"]
QUERIES_FILE = Path(os.getenv("QUERIES_FILE_OVERRIDE")) if os.getenv("QUERIES_FILE_OVERRIDE") else BASE_DIR / "queries.txt"

RUN_DATE = datetime.now().strftime("%d-%m-%Y")
EVIDENCE_DIR = BASE_DIR / "evidence" / ENV / RUN_DATE
REPORTS_DIR = BASE_DIR / "reports" / ENV / RUN_DATE
REPORT_FILE = REPORTS_DIR / "Validation_Report.xlsx"
HTML_REPORT_FILE = REPORTS_DIR / "Smoke_Test_Report.html"

TIMEOUT_MS = 90_000
AI_SUMMARY_POLL_INTERVAL = 3_000
AI_SUMMARY_MAX_WAIT = 120_000

# ---------------------------------------------------------------------------
# Reuse logic from validator.py — import classification + audit functions
# ---------------------------------------------------------------------------
sys.path.insert(0, str(BASE_DIR))
from validator import (  # noqa: E402
    classify_bucket, BUCKET_MAP, SLOW_BUCKETS, SECURITY_BUCKETS, THREAT_KEYWORDS,
    LOADING_INDICATORS, is_still_loading,
    extract_claims, extract_evidence, run_contradiction_matrix,
    format_reasoning_log, audit_summary_vs_metrics,
)


def handle_okta_login(page):
    if "okta" not in page.url.lower():
        print("  Already authenticated — skipping Okta login.")
        return

    print("  Okta login page detected. Authenticating...")
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)

    username_field = (
        page.query_selector('input[name="identifier"]')
        or page.query_selector('input[type="text"]')
    )
    if username_field and username_field.is_visible():
        username_field.fill(USERNAME)
        print(f"    Entered username: {USERNAME}")
        next_btn = page.query_selector('input[type="submit"]')
        if next_btn:
            next_btn.click()
            print("    Clicked 'Next'")
            page.wait_for_timeout(3000)

    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)
    password_field = page.query_selector('input[type="password"]')
    if password_field and password_field.is_visible():
        password_field.fill(PASSWORD)
        print("    Entered password")
        verify_btn = page.query_selector('input[type="submit"]')
        if verify_btn:
            verify_btn.click()
            print("    Clicked 'Verify'")

    try:
        page.wait_for_url("**example.internal**", timeout=45000)
    except Exception:
        print(f"    Warning: still on {page.url}")

    page.wait_for_load_state("networkidle", timeout=30000)
    page.wait_for_timeout(5000)
    print(f"  Login complete. URL: {page.url}")


def load_queries():
    with open(QUERIES_FILE, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
    queries = []
    for i, q in enumerate(lines, start=1):
        bucket = classify_bucket(q)
        queries.append({"id": i, "query": q, "bucket": bucket})
    return queries


def navigate_to_home(page):
    page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
    page.wait_for_timeout(3000)
    if "okta" in page.url.lower():
        handle_okta_login(page)
        page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
        page.wait_for_timeout(5000)
    home_btn = page.query_selector('button:has-text("Home")')
    if home_btn and home_btn.is_visible():
        home_btn.click()
        page.wait_for_timeout(2000)


def submit_query(page, query_text):
    search_input = page.wait_for_selector(
        'input[placeholder="Ask me anything about your data..."]',
        state="visible",
        timeout=TIMEOUT_MS,
    )
    search_input.click()
    search_input.fill("")
    search_input.fill(query_text)
    page.wait_for_timeout(500)
    page.keyboard.press("Enter")


def wait_for_ai_summary(page):
    elapsed = 0
    last_status = ""

    while elapsed < AI_SUMMARY_MAX_WAIT:
        page.wait_for_timeout(AI_SUMMARY_POLL_INTERVAL)
        elapsed += AI_SUMMARY_POLL_INTERVAL

        panel_text = page.evaluate("""() => {
            const main = document.querySelector('main');
            if (!main) return '';
            const allDivs = [...main.querySelectorAll('div')];
            for (const div of allDivs) {
                const inner = div.innerText || '';
                if (inner.includes('Data Insights') &&
                    inner.length > 50 &&
                    inner.length < 10000 &&
                    div.offsetParent !== null) {
                    if (!inner.includes('Application Information') &&
                        !inner.includes('Code Quality Trends')) {
                        return inner;
                    }
                }
            }
            return main.innerText || '';
        }""")

        if is_still_loading(panel_text):
            for indicator in LOADING_INDICATORS:
                if indicator.lower() in panel_text.lower():
                    if indicator != last_status:
                        print(f"    [{elapsed // 1000}s] {indicator}...")
                        last_status = indicator
                    break
            continue

        if len(panel_text) > 250:
            print(f"    [{elapsed // 1000}s] AI summary complete.")
            return panel_text.strip()

        if elapsed < 15_000:
            continue

        print(f"    [{elapsed // 1000}s] Summary seems short ({len(panel_text)} chars), capturing anyway.")
        return panel_text.strip()

    print(f"    [{elapsed // 1000}s] Timeout reached. Capturing current state.")
    return page.evaluate("""() => {
        const main = document.querySelector('main');
        return main ? main.innerText : '';
    }""").strip()


def extract_visualization_text(page):
    return page.evaluate("""() => {
        const parts = [];
        const allDivs = [...document.querySelectorAll('div')];
        for (const div of allDivs) {
            const text = div.textContent || '';
            if (text.includes('Application Information') &&
                div.offsetParent !== null && text.length < 3000) {
                parts.push(div.innerText);
                break;
            }
        }
        const metricSpans = document.querySelectorAll('span[class*="sc-eEVuZf"]');
        for (const span of metricSpans) {
            if (span.offsetParent !== null && span.textContent.trim()) {
                parts.push(span.textContent.trim());
            }
        }
        const legendItems = document.querySelectorAll('.recharts-legend-wrapper');
        for (const item of legendItems) {
            if (item.offsetParent !== null) parts.push(item.innerText);
        }
        for (const div of allDivs) {
            const text = div.textContent || '';
            if ((text.includes('Code Quality Metrics') ||
                 text.includes('Vulnerability') ||
                 text.includes('Code Coverage')) &&
                div.offsetParent !== null &&
                text.length > 50 && text.length < 3000) {
                parts.push(div.innerText);
                break;
            }
        }
        return [...new Set(parts)].join('\\n---\\n');
    }""").strip()


def run_validation():
    queries = load_queries()
    results = []

    print(f"ENV: {ENV.upper()}")
    print(f"Loaded {len(queries)} queries from {QUERIES_FILE}")
    print(f"Target app: {APP_URL}")
    print(f"Session: {SESSION_DIR}")
    print(f"Reports → {REPORTS_DIR}")
    print("-" * 60)

    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(SESSION_DIR),
            headless=False,
            slow_mo=300,
            viewport={"width": 1920, "height": 1080},
        )

        page = context.pages[0] if context.pages else context.new_page()
        page.goto(APP_URL, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
        page.wait_for_timeout(3000)
        handle_okta_login(page)

        if "example.internal" not in page.url:
            page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
            page.wait_for_timeout(5000)

        print(f"App ready at: {page.url}")

        for idx, query_obj in enumerate(queries, start=1):
            query_id = query_obj.get("id", idx)
            query_text = query_obj["query"]
            bucket = query_obj.get("bucket", "General")
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            print(f"\n[{idx}/{len(queries)}] [{bucket}] Query: {query_text}")

            bucket_evidence_dir = EVIDENCE_DIR / bucket
            bucket_evidence_dir.mkdir(parents=True, exist_ok=True)

            row = {
                "Env": ENV.upper(),
                "Query ID": query_id,
                "Bucket": bucket,
                "Query": query_text,
                "Timestamp": timestamp,
                "AI Summary Text": "",
                "Metric Cards Text": "",
                "Claims Extracted": 0,
                "Evidence Extracted": 0,
                "Defects Found": 0,
                "Warnings Found": 0,
                "Status": "Error",
                "Reasoning Log": "",
                "Screenshot": "",
                "Has Threat": False,
            }

            max_retries = 2
            for attempt in range(max_retries + 1):
                try:
                    navigate_to_home(page)
                    submit_query(page, query_text)
                    print("  Query submitted. Waiting for AI summary...")

                    summary_text = wait_for_ai_summary(page)

                    page_text = page.evaluate("() => document.body.innerText || ''")
                    has_client_error = any(
                        err in page_text.lower()
                        for err in ["client error", "http error", "status: 4", "status: 5", "error 4", "error 5", "something went wrong"]
                    )
                    if has_client_error and attempt < max_retries:
                        print(f"  Client error detected. Refresh + retry (attempt {attempt + 2})...")
                        page.reload(wait_until="networkidle", timeout=30000)
                        page.wait_for_timeout(3000)
                        if "okta" in page.url.lower():
                            handle_okta_login(page)
                            page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
                            page.wait_for_timeout(5000)
                        continue

                    row["AI Summary Text"] = summary_text
                    print(f"  AI summary captured ({len(summary_text)} chars)")

                    print("  Waiting for visualization panel to load...")
                    try:
                        page.wait_for_load_state("networkidle", timeout=20000)
                    except Exception:
                        pass
                    if bucket in SLOW_BUCKETS:
                        print(f"  [{bucket}] Extra wait for security graphs...")
                        page.wait_for_timeout(8000)
                    else:
                        page.wait_for_timeout(5000)

                    metrics_text = extract_visualization_text(page)
                    row["Metric Cards Text"] = metrics_text
                    print(f"  Metrics captured ({len(metrics_text)} chars)")

                    combined_text_lower = (summary_text + " " + metrics_text).lower()
                    row["Has Threat"] = any(kw in combined_text_lower for kw in THREAT_KEYWORDS)

                    ts_str = datetime.now().strftime('%Y%m%d_%H%M%S')
                    shot_names = []
                    part_num = 0

                    page.evaluate("""() => {
                        window.scrollTo(0, 0);
                        document.querySelectorAll('*').forEach(el => { el.scrollTop = 0; });
                    }""")
                    page.wait_for_timeout(500)

                    part_num += 1
                    shot_name = f"query_{query_id}_part{part_num}_{ts_str}.png"
                    page.screenshot(path=str(bucket_evidence_dir / shot_name))
                    shot_names.append(f"{bucket}/{shot_name}")

                    scroll_panels = page.evaluate("""() => {
                        const raw = [];
                        const candidates = document.querySelectorAll('div, section, main, aside');
                        for (const el of candidates) {
                            const style = window.getComputedStyle(el);
                            const ov = style.overflowY;
                            if ((ov === 'auto' || ov === 'scroll' || ov === 'overlay') &&
                                el.scrollHeight > el.clientHeight + 50 &&
                                el.clientHeight >= 100 &&
                                el.offsetParent !== null) {
                                const rect = el.getBoundingClientRect();
                                raw.push({ el, rect, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight });
                            }
                        }
                        const midX = window.innerWidth / 2;
                        const filtered = [];
                        for (let i = 0; i < raw.length; i++) {
                            const a = raw[i];
                            const aSide = (a.rect.left + a.rect.width / 2) < midX ? 'L' : 'R';
                            let dominated = false;
                            for (let j = 0; j < raw.length; j++) {
                                if (i === j) continue;
                                const b = raw[j];
                                const bSide = (b.rect.left + b.rect.width / 2) < midX ? 'L' : 'R';
                                if (aSide === bSide && b.el.contains(a.el) && b.el !== a.el) {
                                    dominated = true; break;
                                }
                            }
                            if (!dominated) filtered.push(a);
                        }
                        const results = [];
                        for (let i = 0; i < filtered.length; i++) {
                            const p = filtered[i];
                            const id = 'sp_' + i;
                            p.el.setAttribute('data-scroll-id', id);
                            results.push({
                                id, scrollHeight: p.scrollHeight, clientHeight: p.clientHeight,
                                side: (p.rect.left + p.rect.width / 2) < midX ? 'LEFT' : 'RIGHT',
                            });
                        }
                        return results;
                    }""")

                    for panel in scroll_panels:
                        panel_id = panel["id"]
                        remaining = panel["scrollHeight"] - panel["clientHeight"]
                        step_size = panel["clientHeight"]
                        steps = max(1, -(-remaining // step_size))

                        page.evaluate("""() => {
                            document.querySelectorAll('[data-scroll-id]').forEach(el => { el.scrollTop = 0; });
                        }""")
                        page.wait_for_timeout(300)

                        for step in range(1, steps + 1):
                            page.evaluate(f"""() => {{
                                const el = document.querySelector('[data-scroll-id="{panel_id}"]');
                                if (el) el.scrollTop = {step * step_size};
                            }}""")
                            page.wait_for_timeout(500)

                            part_num += 1
                            shot_name = f"query_{query_id}_part{part_num}_{ts_str}.png"
                            page.screenshot(path=str(bucket_evidence_dir / shot_name))
                            shot_names.append(f"{bucket}/{shot_name}")

                    page.evaluate("""() => {
                        window.scrollTo(0, 0);
                        document.querySelectorAll('[data-scroll-id]').forEach(el => {
                            el.scrollTop = 0;
                            el.removeAttribute('data-scroll-id');
                        });
                    }""")

                    row["Screenshot"] = " | ".join(shot_names)
                    print(f"  Screenshots: {part_num} parts captured (panels: {len(scroll_panels)})")

                    audit = audit_summary_vs_metrics(summary_text, metrics_text)
                    row["Claims Extracted"] = audit["claims_extracted"]
                    row["Evidence Extracted"] = audit["evidence_extracted"]
                    row["Defects Found"] = audit["defect_count"]
                    row["Warnings Found"] = audit["warning_count"]
                    row["Status"] = audit["status"]
                    row["Reasoning Log"] = audit["reasoning_log"]
                    print(f"  Result: {audit['status']} ({audit['defect_count']} defects, {audit['warning_count']} warnings)")
                    break

                except PlaywrightTimeout as e:
                    if attempt < max_retries:
                        print(f"  Timeout on attempt {attempt + 1}. Refresh + retry...")
                        try:
                            page.reload(wait_until="networkidle", timeout=30000)
                            page.wait_for_timeout(3000)
                            if "okta" in page.url.lower():
                                handle_okta_login(page)
                                page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
                                page.wait_for_timeout(5000)
                        except Exception:
                            pass
                        continue
                    row["Status"] = "Error"
                    row["Reasoning Log"] = f"Timeout after {max_retries + 1} attempts: {e}"
                    print(f"  ERROR: Timeout after retries - {e}")
                    try:
                        err_name = f"error_q{query_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                        page.screenshot(path=str(EVIDENCE_DIR / err_name))
                        row["Screenshot"] = err_name
                    except Exception:
                        pass

                except Exception as e:
                    if attempt < max_retries:
                        print(f"  Error on attempt {attempt + 1}: {e}. Retrying...")
                        try:
                            page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
                            page.wait_for_timeout(3000)
                            if "okta" in page.url.lower():
                                handle_okta_login(page)
                                page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
                                page.wait_for_timeout(5000)
                        except Exception:
                            pass
                        continue
                    row["Status"] = "Error"
                    row["Reasoning Log"] = f"Unexpected error after retries: {e}"
                    print(f"  ERROR: {e}")

            results.append(row)

        context.close()

    df = pd.DataFrame(results)
    column_order = [
        "Env", "Query ID", "Bucket", "Query", "Timestamp", "Status",
        "Has Threat", "Defects Found", "Warnings Found",
        "Claims Extracted", "Evidence Extracted",
        "Reasoning Log",
        "AI Summary Text", "Metric Cards Text",
        "Screenshot",
    ]
    df = df[[c for c in column_order if c in df.columns]]

    with pd.ExcelWriter(str(REPORT_FILE), engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Audit Results")
        ws = writer.sheets["Audit Results"]

        for col_idx, column in enumerate(df.columns, start=1):
            if column in ("Reasoning Log", "AI Summary Text", "Metric Cards Text"):
                ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = 80
            else:
                max_len = max(
                    len(str(column)),
                    df[column].astype(str).str.len().max() if len(df) > 0 else 0,
                )
                ws.column_dimensions[
                    ws.cell(row=1, column=col_idx).column_letter
                ].width = min(max_len + 2, 40)

        from openpyxl.styles import Alignment
        if "Reasoning Log" in df.columns:
            reasoning_col_idx = list(df.columns).index("Reasoning Log") + 1
            for row_num in range(2, len(df) + 2):
                ws.cell(row=row_num, column=reasoning_col_idx).alignment = Alignment(
                    wrap_text=True, vertical="top"
                )

    total_defects = df["Defects Found"].sum() if "Defects Found" in df.columns else 0
    total_warnings = df["Warnings Found"].sum() if "Warnings Found" in df.columns else 0
    print("\n" + "=" * 60)
    print(f"ENV: {ENV.upper()}")
    print(f"EXCEL REPORT: {REPORT_FILE}")
    print(f"Total queries: {len(results)}")
    print(f"  Pass:    {sum(1 for r in results if r['Status'] == 'Pass')}")
    print(f"  Defect:  {sum(1 for r in results if r['Status'] == 'Defect')}")
    print(f"  Warning: {sum(1 for r in results if r['Status'] == 'Warning')}")
    print(f"  Error:   {sum(1 for r in results if r['Status'] == 'Error')}")
    print(f"  Total individual defects: {total_defects}")
    print(f"  Total individual warnings: {total_warnings}")
    print("=" * 60)

    try:
        from generate_html_report import generate_html_report
        generate_html_report(results, str(HTML_REPORT_FILE))
        print(f"HTML REPORT:  {HTML_REPORT_FILE}")
    except Exception as e:
        print(f"HTML report generation failed: {e}")


if __name__ == "__main__":
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    run_validation()
