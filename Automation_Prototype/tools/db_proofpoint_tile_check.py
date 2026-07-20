import os
"""Pull the latest row from proofpoint_compliance_summary and try to reconcile
against the dashboard tile values. Also derive the same numbers from the
detail table (proofpoint_cmdb_compliance) so we have the underlying SQL.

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
    "CMDB WORKSTATIONS": 5028,
    "CLIENT INSTALLED":  4710,
    "NOT INSTALLED":      291,
    "Windows":           4054,
    "macOS":              931,
    "No OS":               43,
    "COMPLIANT":         4521,
    "VER. OUTDATED":      189,
    "NOT PROTECTED":       27,
    "DECOMM.":              0,
    "NO CMDB MATCH":      260,
}

def fetch(cur, sql, params=None):
    cur.execute(sql, params or ())
    return cur.fetchall()

def main():
    conn = psycopg2.connect(**CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    # =========================================================
    # 1) Latest row from proofpoint_compliance_summary
    # =========================================================
    print("=" * 100)
    print("  LATEST ROW of public.proofpoint_compliance_summary")
    print("=" * 100)
    rows = fetch(cur, """
        SELECT *
        FROM public.proofpoint_compliance_summary
        ORDER BY generated_at DESC NULLS LAST, sync_run_id DESC
        LIMIT 1
    """)
    if not rows:
        print("  table is empty.")
        return
    latest = rows[0]
    print(f"  generated_at: {latest.get('generated_at')}")
    print(f"  sync_run_id : {latest.get('sync_run_id')}")
    print()
    # Print every column with its value
    for k, v in latest.items():
        if isinstance(v, dict) or (isinstance(v, str) and v.startswith("{")):
            print(f"     {k:35s} {str(v)[:80]}")
        else:
            print(f"     {k:35s} {v}")

    # =========================================================
    # 2) Reconcile against dashboard targets
    # =========================================================
    print()
    print("=" * 100)
    print("  RECONCILE AGAINST DASHBOARD TILE VALUES")
    print("=" * 100)
    mapping = {
        "CMDB WORKSTATIONS": "total_cmdb_endpoints",
        "COMPLIANT":         "compliant_count",
        "VER. OUTDATED":     "version_outdated",
        "NOT PROTECTED":     "unprotected_count",
        "NO CMDB MATCH":     "not_in_cmdb_count",
        "Windows":           "os_windows",
        "macOS":             "os_macos",
    }
    print(f"  {'tile':<22} {'dashboard':>10} {'db value':>10} {'match':>8}  source col")
    print(f"  {'-'*22} {'-'*10} {'-'*10} {'-'*8}  {'-'*30}")
    for tile, target in TARGETS.items():
        col = mapping.get(tile)
        if col and col in latest:
            v = latest[col]
            match = "OK" if v == target else f"diff {v - target:+d}"
            print(f"  {tile:<22} {target:>10,} {v:>10,} {match:>8}  {col}")
        else:
            print(f"  {tile:<22} {target:>10,} {'?':>10} {'?':>8}  (not in summary)")

    # =========================================================
    # 3) Derive the same numbers from the DETAIL table — gives us the SQL
    # =========================================================
    print()
    print("=" * 100)
    print("  SAME NUMBERS DERIVED FROM proofpoint_cmdb_compliance (latest sync_run)")
    print("=" * 100)
    rows = fetch(cur, """
        WITH latest AS (
          SELECT * FROM public.proofpoint_cmdb_compliance
          WHERE sync_run_id = (SELECT MAX(sync_run_id) FROM public.proofpoint_cmdb_compliance)
        )
        SELECT
          COUNT(*) FILTER (WHERE NOT not_in_cmdb)                                       AS cmdb_workstations,
          COUNT(*) FILTER (WHERE pp_found AND NOT not_in_cmdb)                          AS client_installed,
          COUNT(*) FILTER (WHERE (NOT pp_found) AND NOT not_in_cmdb)                    AS not_installed,
          COUNT(*) FILTER (WHERE is_compliant)                                          AS compliant,
          COUNT(*) FILTER (WHERE pp_found AND check_version IS NOT TRUE)                AS ver_outdated_guess,
          COUNT(*) FILTER (WHERE pp_found AND NOT is_compliant)                         AS pp_found_not_compliant,
          COUNT(*) FILTER (WHERE not_in_cmdb)                                           AS no_cmdb_match,
          COUNT(*) FILTER (WHERE LOWER(COALESCE(cmdb_os_type,'')) LIKE '%%windows%%')   AS os_windows,
          COUNT(*) FILTER (WHERE LOWER(COALESCE(cmdb_os_type,'')) LIKE '%%mac%%'
                                OR LOWER(COALESCE(cmdb_os_type,'')) LIKE '%%osx%%')      AS os_macos,
          COUNT(*) FILTER (WHERE COALESCE(cmdb_os_type,'') = ''
                                OR cmdb_os_type IS NULL)                                AS no_os,
          COUNT(*)                                                                       AS total_rows_in_run
        FROM latest
    """)
    derived = rows[0]
    for k, v in derived.items():
        print(f"     {k:30s} {v:,}")

    # =========================================================
    # 4) Same derivation but constrained to workstation asset classes
    # =========================================================
    print()
    print("=" * 100)
    print("  SAME — filtered to workstation asset_class (more accurate)")
    print("=" * 100)
    # First show what asset_class values appear in this table
    rows = fetch(cur, """
        SELECT cmdb_os_type, COUNT(*) AS n
        FROM public.proofpoint_cmdb_compliance
        WHERE sync_run_id = (SELECT MAX(sync_run_id) FROM public.proofpoint_cmdb_compliance)
        GROUP BY cmdb_os_type ORDER BY n DESC
    """)
    print(f"  cmdb_os_type distribution in latest sync:")
    for r in rows:
        print(f"     {str(r['cmdb_os_type'] or '(null)')[:35]:35} {r['n']:,}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
