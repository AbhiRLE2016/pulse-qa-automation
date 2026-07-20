"""
Consolidate QA2 + PROD smoke test outputs into a global runs folder.

Source layout (from validator_env.py):
    smoke_test/evidence/{env}/{date}/{Bucket}/*.png
    smoke_test/reports/{env}/{date}/Validation_Report.xlsx
    smoke_test/reports/{env}/{date}/Smoke_Test_Report.html

Target layout (global, what the user asked for):
    smoke_test/runs/{date}/qa2/evidence/{Bucket}/*.png
    smoke_test/runs/{date}/qa2/Validation_Report.xlsx
    smoke_test/runs/{date}/qa2/Smoke_Test_Report.html
    smoke_test/runs/{date}/prod/evidence/{Bucket}/*.png
    smoke_test/runs/{date}/prod/Validation_Report.xlsx
    smoke_test/runs/{date}/prod/Smoke_Test_Report.html
    smoke_test/runs/{date}/comparison/QA2_vs_PROD_Smoke_Comparison.html
    smoke_test/runs/{date}/comparison/QA2_vs_PROD_Smoke_Comparison.xlsx

Usage:
    python consolidate_runs.py [DD-MM-YYYY]
"""

import shutil
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUN_DATE = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%d-%m-%Y")
TARGET_ROOT = BASE / "runs" / RUN_DATE


def consolidate_env(env: str):
    src_evidence = BASE / "evidence" / env / RUN_DATE
    src_reports = BASE / "reports" / env / RUN_DATE
    dst = TARGET_ROOT / env

    if not src_evidence.exists() and not src_reports.exists():
        print(f"  {env.upper()}: no source data found — skipping.")
        return

    dst.mkdir(parents=True, exist_ok=True)
    dst_evidence = dst / "evidence"

    # Copy evidence (screenshots organized by bucket)
    if src_evidence.exists():
        if dst_evidence.exists():
            shutil.rmtree(dst_evidence)
        shutil.copytree(src_evidence, dst_evidence)
        png_count = sum(1 for _ in dst_evidence.rglob("*.png"))
        print(f"  {env.upper()}: copied {png_count} screenshots to {dst_evidence}")

    # Copy report files
    if src_reports.exists():
        for f in src_reports.glob("*"):
            shutil.copy2(f, dst / f.name)
            print(f"  {env.upper()}: copied {f.name}")


def main():
    print(f"Consolidating into: {TARGET_ROOT}")
    TARGET_ROOT.mkdir(parents=True, exist_ok=True)

    for env in ("qa1", "qa2", "prod"):
        print(f"\n[{env.upper()}]")
        consolidate_env(env)

    print(f"\nDone. Global folder: {TARGET_ROOT}")
    print(f"  qa2/")
    print(f"  prod/")


if __name__ == "__main__":
    main()
