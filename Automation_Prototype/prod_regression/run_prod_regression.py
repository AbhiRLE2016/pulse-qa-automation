"""
PROD UI Regression - Screenshots Only
=====================================
Layout:  runs/{date}/{app}/{Tool}/qNNNN_template_partN_HHMMSS.png
Capture: explicit Left-then-Right panel scrolling so the FULL content of
both the left card and the right card is captured for each query.
Scope:   smoke_test/queries_9tools.txt (9 tools — Umbrella/SentinelOne/Silverfort excluded by file).
Resume:  re-run any time; rows with screenshots in _progress.xlsx are skipped.

PROD-SPECIFIC: inter_query_delay_seconds=10 — waits 10 seconds between queries
to avoid hitting PROD rate limits / triggering anomaly detection.
"""
import os, sys
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent
PROJECT = BASE.parent
sys.path.insert(0, str(PROJECT))

from _regression_lib import run_regression  # noqa: E402

load_dotenv(PROJECT / ".env")

APP_URL = "https://pulse.example.internal"
USERNAME = os.getenv("APP_USERNAME", "")
PASSWORD = os.getenv("APP_PASSWORD", "")
SESSION_DIR = PROJECT / "session_data_prod"
APPS_FILE = PROJECT / "apps.txt"
QUERIES_FILE = Path(os.getenv("QUERIES_FILE_OVERRIDE") or
                    (PROJECT / "smoke_test" / "queries_9tools.txt"))

RUN_DATE = os.getenv("RUN_DATE_OVERRIDE") or datetime.now().strftime("%d-%m-%Y")
OUT_ROOT = BASE / "runs" / RUN_DATE
PROGRESS_XLSX = OUT_ROOT / "_progress.xlsx"


if __name__ == "__main__":
    run_regression(
        env_label="PROD",
        app_url=APP_URL,
        session_dir=SESSION_DIR,
        username=USERNAME,
        password=PASSWORD,
        apps_file=APPS_FILE,
        queries_file=QUERIES_FILE,
        out_root=OUT_ROOT,
        progress_xlsx=PROGRESS_XLSX,
        inter_query_delay_seconds=10,
    )
