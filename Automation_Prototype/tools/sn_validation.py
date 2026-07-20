"""
Daily validation: compare ServiceNow CMDB live counts vs our DB counts.

Reads SN_INSTANCE / SN_USER / SN_PASS from .env.servicenow (gitignored).
Hits the ServiceNow Table API with `sysparm_count=true` to get row counts
without pulling the full data (lightweight, fast).

Read-only. No write operations.
"""
import os, sys, requests, psycopg2
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
load_dotenv()

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]

# --- load SN creds from .env.servicenow ---
def load_env(path):
    cfg = {}
    if not path.exists():
        return cfg
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        cfg[k.strip()] = v.strip()
    return cfg

sn = load_env(ROOT / ".env.servicenow")
SN_INSTANCE = sn.get("SN_INSTANCE", "").rstrip("/")
SN_USER     = sn.get("SN_USER")
SN_PASS     = sn.get("SN_PASS")
SN_TOKEN    = sn.get("SN_TOKEN")

# --- DB config (same as other tools) ---
DB_CFG = dict(
    host=os.getenv("DB_HOST", ""),
    port=5432, dbname=os.getenv("DB_NAME", "data-ingestion"), user=os.getenv("DB_USER", ""), password=os.getenv("DB_PASSWORD", ""),
    sslmode="require", connect_timeout=15,
)


# --- ServiceNow helpers ---
def sn_count(table, query=None):
    """Return total row count for a SN table. Optionally filter with sysparm_query."""
    url = f"{SN_INSTANCE}/api/now/table/{table}"
    params = {"sysparm_count": "true", "sysparm_limit": 1}
    if query:
        params["sysparm_query"] = query
    headers = {"Accept": "application/json"}
    auth = None
    if SN_TOKEN:
        headers["Authorization"] = f"Bearer {SN_TOKEN}"
    elif SN_USER and SN_PASS:
        auth = (SN_USER, SN_PASS)
    r = requests.get(url, params=params, headers=headers, auth=auth, timeout=30)
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}: {r.text[:200]}"
    # SN returns X-Total-Count header when sysparm_count requested, but it's also
    # usually visible in 'result' as an array. Use header first, fall back to len(result).
    total = r.headers.get("X-Total-Count")
    if total is not None:
        return int(total), None
    try:
        return len(r.json().get("result", [])), None
    except Exception:
        return None, "unexpected response shape"


def sn_stats_count(table, query=None):
    """Use the Aggregate API for exact count without paging."""
    url = f"{SN_INSTANCE}/api/now/stats/{table}"
    params = {"sysparm_count": "true"}
    if query:
        params["sysparm_query"] = query
    headers = {"Accept": "application/json"}
    auth = None
    if SN_TOKEN:
        headers["Authorization"] = f"Bearer {SN_TOKEN}"
    elif SN_USER and SN_PASS:
        auth = (SN_USER, SN_PASS)
    r = requests.get(url, params=params, headers=headers, auth=auth, timeout=30)
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}: {r.text[:200]}"
    try:
        data = r.json().get("result", {})
        stats = data.get("stats", {}) if isinstance(data, dict) else {}
        return int(stats.get("count", 0)), None
    except Exception as e:
        return None, f"parse error: {e}"


# --- DB helper ---
def db_count(table, where=None):
    sql = f"SELECT COUNT(*) FROM public.{table}"
    if where:
        sql += f" WHERE {where}"
    conn = psycopg2.connect(**DB_CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor()
    cur.execute(sql)
    n = cur.fetchone()[0]
    cur.close(); conn.close()
    return n


def db_max_synced(table):
    conn = psycopg2.connect(**DB_CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor()
    cur.execute(f"SELECT MAX(last_synced_at) FROM public.{table} WHERE deleted_at IS NULL")
    v = cur.fetchone()[0]
    cur.close(); conn.close()
    return v


# --- Validation plan ---
COMPARISONS = [
    # (label, sn_table, sn_filter, db_table, db_filter)
    ("CMDB Computers (workstations)",
     "cmdb_ci_computer", "install_status=1",
     "cmdb_workstations_new", "deleted_at IS NULL"),
    ("CMDB Servers",
     "cmdb_ci_server",   "install_status=1",
     "cmdb_servers",     "deleted_at IS NULL"),
    ("CMDB Applications",
     "cmdb_ci_appl",     "install_status=1",
     "cmdb_applications", "deleted_at IS NULL"),
]


def main():
    if not SN_INSTANCE or (not SN_TOKEN and not (SN_USER and SN_PASS)):
        print("ERROR: missing SN credentials. Check .env.servicenow")
        sys.exit(1)

    print(f"ServiceNow instance: {SN_INSTANCE}")
    print(f"Run timestamp:       {datetime.now().isoformat(timespec='seconds')}")
    print()

    # First test: hit cmdb_ci with a 1-row query to confirm auth works
    print("Auth test (fetch 1 row from cmdb_ci_computer)...")
    n, err = sn_stats_count("cmdb_ci_computer")
    if err:
        print(f"  ❌ FAILED: {err}")
        print()
        print("  Possible causes:")
        print("  - SSO required: basic auth disabled for this user. Need an API service account or OAuth token.")
        print("  - MFA enabled.")
        print("  - User lacks REST API access role (typically 'rest_service' or 'admin').")
        print("  - Wrong instance URL.")
        return
    print(f"  ✅ OK — cmdb_ci_computer has {n:,} total rows")
    print()

    # Main comparison
    print(f"  {'Source':<35} {'SN':>10} {'DB':>10} {'Δ':>+8}  {'DB last sync':>30}")
    print("  " + "-" * 100)
    for label, sn_table, sn_filter, db_table, db_filter in COMPARISONS:
        sn_n, err = sn_stats_count(sn_table, sn_filter)
        if err:
            print(f"  {label:<35} {'?':>10} {'?':>10}  SN error: {err}")
            continue
        try:
            db_n = db_count(db_table, db_filter)
        except Exception as e:
            print(f"  {label:<35} {sn_n:>10,} {'?':>10}  DB error: {e}")
            continue
        last_sync = db_max_synced(db_table)
        delta = db_n - sn_n
        print(f"  {label:<35} {sn_n:>10,} {db_n:>10,} {delta:>+8,}  {str(last_sync):>30}")

    print()
    print("Done.")


if __name__ == "__main__":
    main()
