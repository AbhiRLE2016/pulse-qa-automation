"""
Run only the 4 missing queries and append to today's 20-04-2026 Validation Report.
"""
import sys
from datetime import datetime
from pathlib import Path
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Import from validator
sys.path.insert(0, str(Path(__file__).parent))
from validator import (
    APP_URL, USERNAME, PASSWORD, SESSION_DIR, EVIDENCE_DIR, REPORTS_DIR,
    REPORT_FILE, HTML_REPORT_FILE, TIMEOUT_MS, SLOW_BUCKETS, THREAT_KEYWORDS,
    classify_bucket, handle_okta_login, navigate_to_home, submit_query,
    wait_for_ai_summary, extract_visualization_text, audit_summary_vs_metrics,
)
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

MISSING_QUERIES = [
    "Code quality of all applicaations",
    "Compare the defects of CMDM vs Core services",
    "Defects of all the applications",
    "Performance of all the applications",
]


def run():
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    SESSION_DIR.mkdir(parents=True, exist_ok=True)

    # Load existing report
    existing_df = pd.read_excel(str(REPORT_FILE), sheet_name="Audit Results")
    start_id = int(existing_df["Query ID"].max()) + 1
    print(f"Existing rows: {len(existing_df)}, starting new IDs at: {start_id}")

    new_rows = []

    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(SESSION_DIR),
            headless=False,
            slow_mo=300,
            viewport={"width": 1920, "height": 1080},
        )
        page = context.pages[0] if context.pages else context.new_page()

        try:
            page.goto(APP_URL, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
        except Exception as e:
            print(f"Initial nav: {str(e)[:80]}")
        page.wait_for_timeout(3000)
        handle_okta_login(page)
        if "example.internal" not in page.url:
            page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
            page.wait_for_timeout(5000)
        print(f"App ready: {page.url}\n")

        for idx, query_text in enumerate(MISSING_QUERIES, 0):
            query_id = start_id + idx
            bucket = classify_bucket(query_text)
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            print(f"\n[{idx+1}/{len(MISSING_QUERIES)}] [{bucket}] {query_text}")

            bucket_evidence_dir = EVIDENCE_DIR / bucket
            bucket_evidence_dir.mkdir(parents=True, exist_ok=True)

            row = {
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

            try:
                navigate_to_home(page)
                submit_query(page, query_text)
                print("  Query submitted. Waiting for AI summary...")

                summary_text = wait_for_ai_summary(page)
                row["AI Summary Text"] = summary_text
                print(f"  AI summary: {len(summary_text)} chars")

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
                print(f"  Metrics: {len(metrics_text)} chars")

                combined = (summary_text + " " + metrics_text).lower()
                row["Has Threat"] = any(kw in combined for kw in THREAT_KEYWORDS)

                # Screenshots — simplified version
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
                            el.clientHeight >= 100 && el.offsetParent !== null) {
                            const rect = el.getBoundingClientRect();
                            raw.push({ el, rect, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight });
                        }
                    }
                    const midX = window.innerWidth / 2;
                    const filtered = [];
                    for (let i = 0; i < raw.length; i++) {
                        const a = raw[i];
                        let dominated = false;
                        for (let j = 0; j < raw.length; j++) {
                            if (i === j) continue;
                            const b = raw[j];
                            if (b.el.contains(a.el) && b.el !== a.el) { dominated = true; break; }
                        }
                        if (!dominated) filtered.push(a);
                    }
                    const results = [];
                    for (let i = 0; i < filtered.length; i++) {
                        const p = filtered[i];
                        const id = 'sp_' + i;
                        p.el.setAttribute('data-scroll-id', id);
                        results.push({ id, scrollHeight: p.scrollHeight, clientHeight: p.clientHeight });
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
                        el.scrollTop = 0; el.removeAttribute('data-scroll-id');
                    });
                }""")

                row["Screenshot"] = " | ".join(shot_names)
                print(f"  Screenshots: {part_num} parts")

                audit = audit_summary_vs_metrics(summary_text, metrics_text)
                row["Claims Extracted"] = audit["claims_extracted"]
                row["Evidence Extracted"] = audit["evidence_extracted"]
                row["Defects Found"] = audit["defect_count"]
                row["Warnings Found"] = audit["warning_count"]
                row["Status"] = audit["status"]
                row["Reasoning Log"] = audit["reasoning_log"]

                print(f"  Result: {audit['status']} ({audit['defect_count']} defects, {audit['warning_count']} warnings)")

            except Exception as e:
                print(f"  ERROR: {e}")
                row["Reasoning Log"] = f"Error: {e}"

            new_rows.append(row)

        context.close()

    # Append to existing report
    new_df = pd.DataFrame(new_rows)
    combined_df = pd.concat([existing_df, new_df], ignore_index=True)

    column_order = [
        "Query ID", "Bucket", "Query", "Timestamp", "Status",
        "Has Threat", "Defects Found", "Warnings Found",
        "Claims Extracted", "Evidence Extracted",
        "Reasoning Log", "AI Summary Text", "Metric Cards Text", "Screenshot",
    ]
    combined_df = combined_df[[c for c in column_order if c in combined_df.columns]]

    with pd.ExcelWriter(str(REPORT_FILE), engine="openpyxl") as writer:
        combined_df.to_excel(writer, index=False, sheet_name="Audit Results")
        ws = writer.sheets["Audit Results"]
        for col_idx, column in enumerate(combined_df.columns, start=1):
            if column in ("Reasoning Log", "AI Summary Text", "Metric Cards Text"):
                ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = 80
            else:
                max_len = max(len(str(column)), combined_df[column].astype(str).str.len().max() if len(combined_df) > 0 else 0)
                ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = min(max_len + 2, 40)
        from openpyxl.styles import Alignment
        reasoning_col_idx = list(combined_df.columns).index("Reasoning Log") + 1
        for row_num in range(2, len(combined_df) + 2):
            ws.cell(row=row_num, column=reasoning_col_idx).alignment = Alignment(wrap_text=True, vertical="top")

    print(f"\nUpdated Excel: {REPORT_FILE}")

    # Regenerate HTML
    from generate_html_report import generate_html_report
    results = combined_df.to_dict("records")
    for r in results:
        for k in ["Bucket", "Query", "Screenshot"]:
            if k not in r or (isinstance(r.get(k), float) and pd.isna(r[k])):
                r[k] = ""
    generate_html_report(results, str(HTML_REPORT_FILE))
    print(f"Updated HTML: {HTML_REPORT_FILE}")

    print(f"\n{'='*60}")
    print(f"Total queries now: {len(combined_df)}")
    print(f"  Pass:    {sum(1 for r in results if r['Status'] == 'Pass')}")
    print(f"  Defect:  {sum(1 for r in results if r['Status'] == 'Defect')}")
    print(f"  Warning: {sum(1 for r in results if r['Status'] == 'Warning')}")
    print(f"  Error:   {sum(1 for r in results if r['Status'] == 'Error')}")
    print(f"{'='*60}")


if __name__ == "__main__":
    run()
