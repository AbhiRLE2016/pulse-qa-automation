"""
Re-run a specific list of queries on QA2 (or PROD) and patch the existing
Validation_Report.xlsx in-place. Only the listed query IDs are re-executed;
all other rows are preserved. New screenshots replace the old ones for those
queries.

Usage:
    python rerun_failed_queries.py qa2 5 15 21
    python rerun_failed_queries.py prod 7
"""

import os
import sys
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if len(sys.argv) < 3:
    print("Usage: python rerun_failed_queries.py <qa2|prod> <qid1> [qid2 ...]")
    sys.exit(1)

ENV = sys.argv[1].lower()
RERUN_QIDS = sorted(set(int(x) for x in sys.argv[2:]))
if ENV not in ("qa1", "qa2", "prod"):
    print(f"ERROR: env must be 'qa1', 'qa2' or 'prod', got '{ENV}'")
    sys.exit(1)

ENV_CONFIG = {
    "qa1": {
        "url": "https://pulse.example.internal",
        "session_dir_name": "session_data",
        "username": None,
        "password": None,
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
        "username": os.getenv("APP_USERNAME", ""),
        "password": os.getenv("APP_PASSWORD", ""),
    },
}
CFG = ENV_CONFIG[ENV]

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR.parent / ".env")

APP_URL = CFG["url"]
USERNAME = CFG["username"] or os.getenv("APP_USERNAME")
PASSWORD = CFG["password"] or os.getenv("APP_PASSWORD")

SESSION_DIR = BASE_DIR.parent / CFG["session_dir_name"]
QUERIES_FILE = BASE_DIR / "queries.txt"

RUN_DATE = datetime.now().strftime("%d-%m-%Y")
EVIDENCE_DIR = BASE_DIR / "evidence" / ENV / RUN_DATE
REPORTS_DIR = BASE_DIR / "reports" / ENV / RUN_DATE
REPORT_FILE = REPORTS_DIR / "Validation_Report.xlsx"
HTML_REPORT_FILE = REPORTS_DIR / "Smoke_Test_Report.html"

TIMEOUT_MS = 90_000
AI_SUMMARY_POLL_INTERVAL = 3_000
AI_SUMMARY_MAX_WAIT = 180_000  # bumped to 3 min for stuck queries

# Reuse logic
sys.path.insert(0, str(BASE_DIR))
from validator import (  # noqa: E402
    classify_bucket, SLOW_BUCKETS, THREAT_KEYWORDS,
    LOADING_INDICATORS, is_still_loading,
    audit_summary_vs_metrics,
)
from validator_env import (  # noqa: E402
    handle_okta_login, navigate_to_home, submit_query,
    wait_for_ai_summary, extract_visualization_text,
)


def load_queries():
    with open(QUERIES_FILE, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
    queries = []
    for i, q in enumerate(lines, start=1):
        bucket = classify_bucket(q)
        queries.append({"id": i, "query": q, "bucket": bucket})
    return queries


def run_one_query(page, query_obj):
    """Execute a single query; return result row dict."""
    query_id = query_obj["id"]
    query_text = query_obj["query"]
    bucket = query_obj["bucket"]
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    print(f"\n[Q{query_id}] [{bucket}] {query_text}")

    bucket_evidence_dir = EVIDENCE_DIR / bucket
    bucket_evidence_dir.mkdir(parents=True, exist_ok=True)

    # Wipe stale screenshots for this query so the patched report only references new ones
    for old in bucket_evidence_dir.glob(f"query_{query_id}_part*.png"):
        try:
            old.unlink()
            print(f"  Removed stale screenshot: {old.name}")
        except Exception:
            pass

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

    max_retries = 3  # extra retries for rerun
    for attempt in range(max_retries + 1):
        try:
            navigate_to_home(page)
            submit_query(page, query_text)
            print(f"  Attempt {attempt + 1}: query submitted, awaiting AI summary...")

            summary_text = wait_for_ai_summary(page)

            page_text = page.evaluate("() => document.body.innerText || ''")
            has_client_error = any(
                err in page_text.lower()
                for err in ["client error", "http error", "status: 4", "status: 5", "error 4", "error 5", "something went wrong"]
            )

            # Extra check: detect placeholder "is loading on the right panel" — that's intentional
            is_dashboard_placeholder = "is loading on the right panel" in summary_text
            # Detect genuinely stuck loading (loading indicator still in text)
            still_loading = is_still_loading(summary_text) and not is_dashboard_placeholder
            # Detect empty/blank response
            real_body = summary_text.split("Real-time analytics and visualizations", 1)
            body_text = real_body[1].strip() if len(real_body) > 1 else summary_text.strip()
            is_blank = len(body_text) < 100

            if (has_client_error or still_loading or is_blank) and attempt < max_retries:
                reason = "client error" if has_client_error else ("still loading" if still_loading else "blank response")
                print(f"  {reason} — refresh + retry...")
                page.reload(wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(5000)
                if "okta" in page.url.lower():
                    handle_okta_login(page)
                    page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
                    page.wait_for_timeout(5000)
                continue

            row["AI Summary Text"] = summary_text
            print(f"  AI summary captured ({len(summary_text)} chars)")

            try:
                page.wait_for_load_state("networkidle", timeout=20000)
            except Exception:
                pass
            if bucket in SLOW_BUCKETS:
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
            print(f"  Screenshots: {part_num} parts captured")

            audit = audit_summary_vs_metrics(summary_text, metrics_text)
            row["Claims Extracted"] = audit["claims_extracted"]
            row["Evidence Extracted"] = audit["evidence_extracted"]
            row["Defects Found"] = audit["defect_count"]
            row["Warnings Found"] = audit["warning_count"]
            row["Status"] = audit["status"]
            row["Reasoning Log"] = audit["reasoning_log"]
            print(f"  Result: {audit['status']} ({audit['defect_count']}D, {audit['warning_count']}W)")
            return row

        except PlaywrightTimeout as e:
            if attempt < max_retries:
                print(f"  Timeout on attempt {attempt + 1}: {e}. Retrying...")
                try:
                    page.reload(wait_until="networkidle", timeout=30000)
                    page.wait_for_timeout(5000)
                except Exception:
                    pass
                continue
            row["Status"] = "Error"
            row["Reasoning Log"] = f"Timeout after {max_retries + 1} attempts"
            print(f"  ERROR: Timeout after retries")
            return row

        except Exception as e:
            if attempt < max_retries:
                print(f"  Error on attempt {attempt + 1}: {e}. Retrying...")
                try:
                    page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
                    page.wait_for_timeout(5000)
                except Exception:
                    pass
                continue
            row["Status"] = "Error"
            row["Reasoning Log"] = f"Unexpected error: {e}"
            print(f"  ERROR: {e}")
            return row


def main():
    print(f"ENV: {ENV.upper()}")
    print(f"Re-running query IDs: {RERUN_QIDS}")
    print(f"Existing report: {REPORT_FILE}")
    print(f"App URL: {APP_URL}")
    print("-" * 60)

    if not REPORT_FILE.exists():
        print(f"ERROR: existing report not found at {REPORT_FILE}")
        sys.exit(1)

    queries = load_queries()
    rerun_queries = [q for q in queries if q["id"] in RERUN_QIDS]
    if not rerun_queries:
        print(f"ERROR: no queries match the requested IDs in queries.txt")
        sys.exit(1)

    # Backup existing report
    backup = REPORT_FILE.with_suffix(".xlsx.bak")
    shutil.copy2(REPORT_FILE, backup)
    print(f"Backed up existing report to {backup}")

    df_existing = pd.read_excel(REPORT_FILE)
    print(f"Loaded {len(df_existing)} existing rows")

    new_rows = []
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

        for q in rerun_queries:
            new_rows.append(run_one_query(page, q))

        context.close()

    # Patch the report — replace rows by Query ID
    df_existing = df_existing[~df_existing["Query ID"].isin(RERUN_QIDS)]
    df_new = pd.DataFrame(new_rows)
    column_order = [c for c in df_existing.columns if c in df_new.columns]
    df_new = df_new[column_order + [c for c in df_new.columns if c not in column_order]]
    # Align column sets between existing + new
    common_cols = [c for c in df_existing.columns if c in df_new.columns]
    df_existing = df_existing[common_cols]
    df_new = df_new[common_cols]
    df_combined = pd.concat([df_existing, df_new], ignore_index=True)
    df_combined = df_combined.sort_values("Query ID").reset_index(drop=True)

    with pd.ExcelWriter(str(REPORT_FILE), engine="openpyxl") as writer:
        df_combined.to_excel(writer, index=False, sheet_name="Audit Results")
        ws = writer.sheets["Audit Results"]
        for col_idx, column in enumerate(df_combined.columns, start=1):
            if column in ("Reasoning Log", "AI Summary Text", "Metric Cards Text"):
                ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = 80
            else:
                max_len = max(
                    len(str(column)),
                    df_combined[column].astype(str).str.len().max() if len(df_combined) > 0 else 0,
                )
                ws.column_dimensions[
                    ws.cell(row=1, column=col_idx).column_letter
                ].width = min(max_len + 2, 40)
        from openpyxl.styles import Alignment
        if "Reasoning Log" in df_combined.columns:
            idx = list(df_combined.columns).index("Reasoning Log") + 1
            for row_num in range(2, len(df_combined) + 2):
                ws.cell(row=row_num, column=idx).alignment = Alignment(
                    wrap_text=True, vertical="top"
                )

    print("\n" + "=" * 60)
    print(f"Patched report: {REPORT_FILE}")
    print(f"  Re-ran: {len(new_rows)} queries")
    for r in new_rows:
        print(f"    Q{r['Query ID']:>2} {r['Status']:<8} sumLen={len(r['AI Summary Text'])}")
    print("=" * 60)

    # Regenerate HTML report from full data
    try:
        from generate_html_report import generate_html_report
        generate_html_report(df_combined.to_dict("records"), str(HTML_REPORT_FILE))
        print(f"HTML REPORT: {HTML_REPORT_FILE}")
    except Exception as e:
        print(f"HTML report generation failed: {e}")


if __name__ == "__main__":
    main()
