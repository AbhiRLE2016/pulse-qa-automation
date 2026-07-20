import os
"""Reverse-engineer the Umbrella Endpoint Footprint + Compliance Summary tiles
from public.umbrella_cmdb_compliance (or v_umb_compliance_latest).

Dashboard targets:
  CMDB WORKSTATIONS = 5,028
  CLIENT INSTALLED  = 4,710
  NOT INSTALLED     =   291
  Windows           = 4,054
  macOS             =   931
  No OS             =    43
  COMPLIANT         = 4,521
  VER. OUTDATED     =   189
  NOT PROTECTED     =    27
  DECOMM.           =     0
  NO CMDB MATCH     =   260

Read-only."""
import sys, psycopg2, psycopg2.extras
from dotenv import load_dotenv
load_dotenv()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CFG = dict(
    host=os.getenv("DB_HOST", ""),
    port=5432, dbname=os.getenv("DB_NAME", "data-ingestion"), user=os.getenv("DB_USER", ""), password=os.getenv("DB_PASSWORD", ""),
    sslmode="require", connect_timeout=15,
)

TARGETS = {
    "CMDB WORKSTATIONS": 5028, "CLIENT INSTALLED": 4710, "NOT INSTALLED": 291,
    "Windows": 4054, "macOS": 931, "No OS": 43,
    "COMPLIANT": 4521, "VER. OUTDATED": 189, "NOT PROTECTED": 27,
    "DECOMM.": 0, "NO CMDB MATCH": 260,
}

def fetch(cur, sql, params=None):
    cur.execute(sql, params or ())
    return cur.fetchall()

def main():
    conn = psycopg2.connect(**CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    # ---- Distinct values in umbrella_status enum
    print("=" * 90)
    print("  Distinct umbrella_status (latest sync)")
    print("=" * 90)
    rows = fetch(cur, "SELECT umbrella_status, COUNT(*) AS n FROM public.v_umb_compliance_latest GROUP BY 1 ORDER BY n DESC")
    for r in rows: print(f"     {str(r['umbrella_status'] or '(null)')!r:30}  {r['n']:,}")

    # ---- Distinct values in compliance_status enum
    print()
    print("=" * 90)
    print("  Distinct compliance_status (latest sync)")
    print("=" * 90)
    rows = fetch(cur, "SELECT compliance_status, COUNT(*) AS n FROM public.v_umb_compliance_latest GROUP BY 1 ORDER BY n DESC")
    for r in rows: print(f"     {str(r['compliance_status'] or '(null)')!r:30}  {r['n']:,}")

    # ---- Distinct cmdb_os_type
    print()
    print("=" * 90)
    print("  Distinct cmdb_os_type")
    print("=" * 90)
    rows = fetch(cur, "SELECT cmdb_os_type, COUNT(*) AS n FROM public.v_umb_compliance_latest GROUP BY 1 ORDER BY n DESC")
    for r in rows: print(f"     {str(r['cmdb_os_type'] or '(null)')!r:30}  {r['n']:,}")

    # ---- Distinct cmdb_asset_class
    print()
    print("=" * 90)
    print("  Distinct cmdb_asset_class")
    print("=" * 90)
    rows = fetch(cur, "SELECT cmdb_asset_class, COUNT(*) AS n FROM public.v_umb_compliance_latest GROUP BY 1 ORDER BY n DESC")
    for r in rows: print(f"     {str(r['cmdb_asset_class'] or '(null)')!r:30}  {r['n']:,}")

    # ---- Try to derive tile values
    print()
    print("=" * 90)
    print("  DERIVED TILE VALUES (best-effort mapping)")
    print("=" * 90)
    rows = fetch(cur, """
        SELECT
          COUNT(*)                                                                  AS total_rows,
          COUNT(*) FILTER (WHERE cmdb_ci_sys_id IS NOT NULL)                        AS cmdb_workstations,
          COUNT(*) FILTER (WHERE umbrella_device_id IS NOT NULL
                              AND cmdb_ci_sys_id IS NOT NULL)                       AS client_installed,
          COUNT(*) FILTER (WHERE umbrella_device_id IS NULL
                              AND cmdb_ci_sys_id IS NOT NULL)                       AS not_installed,
          COUNT(*) FILTER (WHERE cmdb_ci_sys_id IS NULL)                            AS no_cmdb_match,
          COUNT(*) FILTER (WHERE LOWER(COALESCE(cmdb_os_type,'')) LIKE '%%windows%%'
                              AND cmdb_ci_sys_id IS NOT NULL)                       AS os_windows,
          COUNT(*) FILTER (WHERE (LOWER(COALESCE(cmdb_os_type,'')) LIKE '%%mac%%'
                                OR LOWER(COALESCE(cmdb_os_type,'')) LIKE '%%osx%%')
                              AND cmdb_ci_sys_id IS NOT NULL)                       AS os_macos,
          COUNT(*) FILTER (WHERE (COALESCE(cmdb_os_type,'') = '' OR cmdb_os_type IS NULL)
                              AND cmdb_ci_sys_id IS NOT NULL)                       AS os_none,
          COUNT(*) FILTER (WHERE compliance_status::text = 'compliant')              AS compliant,
          COUNT(*) FILTER (WHERE compliance_status::text = 'version_outdated')       AS version_outdated,
          COUNT(*) FILTER (WHERE compliance_status::text = 'not_installed')          AS comp_not_installed,
          COUNT(*) FILTER (WHERE compliance_status::text = 'not_protected')          AS not_protected,
          COUNT(*) FILTER (WHERE compliance_status::text = 'decommissioned')         AS decommissioned,
          COUNT(*) FILTER (WHERE compliance_status::text = 'no_cmdb_match')          AS comp_no_cmdb_match
        FROM public.v_umb_compliance_latest
    """)
    d = rows[0]
    for k, v in d.items():
        print(f"     {k:25s} {v:,}")

    # ---- Reconcile
    print()
    print("=" * 90)
    print("  RECONCILE")
    print("=" * 90)
    mapping = {
        "CMDB WORKSTATIONS": "cmdb_workstations",
        "CLIENT INSTALLED":  "client_installed",
        "NOT INSTALLED":     "not_installed",
        "Windows":           "os_windows",
        "macOS":             "os_macos",
        "No OS":             "os_none",
        "COMPLIANT":         "compliant",
        "VER. OUTDATED":     "version_outdated",
        "NOT PROTECTED":     "not_protected",
        "DECOMM.":           "decommissioned",
        "NO CMDB MATCH":     "no_cmdb_match",
    }
    print(f"  {'tile':<20} {'dashboard':>10} {'derived':>10} {'delta':>10}")
    print(f"  {'-'*20} {'-'*10} {'-'*10} {'-'*10}")
    for tile, target in TARGETS.items():
        col = mapping.get(tile, "?")
        v = d.get(col, "?")
        delta = (v - target) if isinstance(v, int) else "?"
        print(f"  {tile:<20} {target:>10,} {(str(v) if not isinstance(v, int) else f'{v:,}'):>10} {(f'{delta:+,}' if isinstance(delta, int) else str(delta)):>10}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
