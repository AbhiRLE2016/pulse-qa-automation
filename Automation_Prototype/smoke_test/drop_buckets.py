"""
Drop specific buckets from each env's Validation_Report.xlsx.
Backs up to .xlsx.predropbak before saving.

Usage:
    python drop_buckets.py 06-05-2026 Umbrella SentinelOne Silverfort
"""

import shutil
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

if len(sys.argv) < 3:
    print("Usage: python drop_buckets.py <DD-MM-YYYY> <Bucket1> [Bucket2 ...]")
    sys.exit(1)

RUN_DATE = sys.argv[1]
DROP_BUCKETS = set(sys.argv[2:])
BASE = Path(__file__).resolve().parent

print(f"Run date: {RUN_DATE}")
print(f"Buckets to drop: {sorted(DROP_BUCKETS)}")

for env in ("qa1", "qa2", "prod"):
    report_path = BASE / "reports" / env / RUN_DATE / "Validation_Report.xlsx"
    if not report_path.exists():
        print(f"[{env.upper()}] not found: {report_path}")
        continue

    # Backup first
    backup_path = report_path.with_suffix(".xlsx.predropbak")
    shutil.copy2(report_path, backup_path)
    df = pd.read_excel(report_path)
    before = len(df)
    df_filtered = df[~df["Bucket"].isin(DROP_BUCKETS)].reset_index(drop=True)
    after = len(df_filtered)

    with pd.ExcelWriter(str(report_path), engine="openpyxl") as writer:
        df_filtered.to_excel(writer, index=False, sheet_name="Audit Results")
        ws = writer.sheets["Audit Results"]
        for col_idx, column in enumerate(df_filtered.columns, start=1):
            if column in ("Reasoning Log", "AI Summary Text", "Metric Cards Text"):
                ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = 80
            else:
                max_len = max(
                    len(str(column)),
                    df_filtered[column].astype(str).str.len().max() if len(df_filtered) > 0 else 0,
                )
                ws.column_dimensions[
                    ws.cell(row=1, column=col_idx).column_letter
                ].width = min(max_len + 2, 40)
        from openpyxl.styles import Alignment
        if "Reasoning Log" in df_filtered.columns:
            idx = list(df_filtered.columns).index("Reasoning Log") + 1
            for row_num in range(2, len(df_filtered) + 2):
                ws.cell(row=row_num, column=idx).alignment = Alignment(
                    wrap_text=True, vertical="top"
                )

    print(f"[{env.upper()}] {before} → {after} rows (dropped {before - after}). Backup: {backup_path.name}")

    # Also regenerate the per-env HTML report
    try:
        sys.path.insert(0, str(BASE))
        from generate_html_report import generate_html_report
        html_path = report_path.parent / "Smoke_Test_Report.html"
        generate_html_report(df_filtered.to_dict("records"), str(html_path))
        print(f"[{env.upper()}] HTML regenerated: {html_path}")
    except Exception as e:
        print(f"[{env.upper()}] HTML regen failed: {e}")

print("\nDone. Now re-run consolidate_runs.py + comparison scripts.")
