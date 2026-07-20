import os
"""
Identify which endpoint-compliance table powers the
'Endpoint Footprint' + 'Compliance Summary' dashboard tile,
then reverse-engineer the SQL behind each tile value.

Tile values to reproduce:
  - CMDB WORKSTATIONS = 5,028
  - CLIENT INSTALLED  = 4,710
  - NOT INSTALLED     =   291
  - OS distribution:  Windows 4054 / macOS 931 / No OS 43
  - COMPLIANT         = 4,521
  - VER. OUTDATED     =   189
  - NOT PROTECTED     =    27
  - DECOMM.           =     0
  - NO CMDB MATCH     =   260
  - Machine types:    desktop, laptop

Read-only SELECTs only.
"""
import sys, psycopg2, psycopg2.extras
from dotenv import load_dotenv
load_dotenv()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CFG = dict(
    host=os.getenv("DB_HOST", ""),
    port=5432, dbname=os.getenv("DB_NAME", "data-ingestion"), user=os.getenv("DB_USER", ""), password=os.getenv("DB_PASSWORD", ""),
    sslmode="require", connect_timeout=15,
)

def fetch(cur, sql, params=None):
    cur.execute(sql, params or ())
    return cur.fetchall()

def main():
    conn = psycopg2.connect(**CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    candidates = [
        ("public", "proofpoint_cmdb_compliance"),
        ("public", "sentinelone_cmdb_compliance"),
        ("public", "umbrella_cmdb_compliance"),
        ("public", "v_s1_compliance_latest"),
        ("public", "v_umb_compliance_latest"),
        ("public", "proofpoint_compliance_summary"),
    ]

    # =================== 1) Show schema + total rows for each ==================
    for schema, table in candidates:
        print()
        print("=" * 100)
        print(f"  {schema}.{table}")
        print("=" * 100)
        try:
            cols = fetch(cur, """
                SELECT column_name, data_type FROM information_schema.columns
                WHERE table_schema = %s AND table_name = %s
                ORDER BY ordinal_position
            """, (schema, table))
            print(f"  Columns ({len(cols)}):")
            for c in cols:
                print(f"     {c['column_name']:35s} {c['data_type']}")

            n = fetch(cur, f'SELECT COUNT(*) AS n FROM "{schema}"."{table}"')
            print(f"  Total rows: {n[0]['n']:,}")

            # If a sync_run_id exists, pick the latest snapshot
            cnames = [c['column_name'] for c in cols]
            if 'sync_run_id' in cnames:
                latest = fetch(cur, f'SELECT MAX(sync_run_id) AS m FROM "{schema}"."{table}"')
                m = latest[0]['m']
                latest_n = fetch(cur, f'SELECT COUNT(*) AS n FROM "{schema}"."{table}" WHERE sync_run_id = %s', (m,))
                print(f"  Latest sync_run_id = {m}, rows in that run: {latest_n[0]['n']:,}")
        except Exception as e:
            print(f"  inspection failed: {type(e).__name__}: {e}")

    # =================== 2) Try to reproduce 5,028 CMDB WORKSTATIONS ==========
    print()
    print("=" * 100)
    print("  REPRODUCE 'CMDB WORKSTATIONS = 5,028'  +  OS distribution check")
    print("=" * 100)

    # Try cmdb_workstations_new with active filter
    r = fetch(cur, """
        SELECT COUNT(*) AS n,
               COUNT(*) FILTER (WHERE LOWER(COALESCE(os_type,'')) LIKE '%%windows%%') AS windows_n,
               COUNT(*) FILTER (WHERE LOWER(COALESCE(os_type,'')) LIKE '%%mac%%'
                                  OR LOWER(COALESCE(os_type,'')) LIKE '%%osx%%')        AS mac_n,
               COUNT(*) FILTER (WHERE COALESCE(os_type,'') = '' OR os_type IS NULL)     AS no_os_n
        FROM public.cmdb_workstations_new
        WHERE deleted_at IS NULL
    """)
    print(f"  cmdb_workstations_new (deleted_at IS NULL):")
    print(f"     total: {r[0]['n']:,}   |   windows: {r[0]['windows_n']:,}   |   mac: {r[0]['mac_n']:,}   |   no_os: {r[0]['no_os_n']:,}")

    # Maybe install_status filter
    r = fetch(cur, """
        SELECT install_status, COUNT(*) AS n
        FROM public.cmdb_workstations_new
        WHERE deleted_at IS NULL
        GROUP BY install_status ORDER BY n DESC
    """)
    print(f"\n  By install_status:")
    for x in r:
        print(f"     {x['install_status']!r:25} {x['n']:,}")

    # =================== 3) Reproduce 4,710 CLIENT INSTALLED ==================
    print()
    print("=" * 100)
    print("  REPRODUCE 'CLIENT INSTALLED = 4,710' from each compliance table")
    print("=" * 100)

    # Proofpoint
    try:
        r = fetch(cur, """
            SELECT
              COUNT(*)                                AS n_total,
              COUNT(*) FILTER (WHERE pp_found)        AS pp_found,
              COUNT(*) FILTER (WHERE NOT pp_found)    AS pp_not_found,
              COUNT(*) FILTER (WHERE NOT cmdb_only AND NOT not_in_cmdb) AS cmdb_matched,
              COUNT(*) FILTER (WHERE NOT not_in_cmdb)                   AS in_cmdb,
              COUNT(*) FILTER (WHERE is_compliant)                      AS is_compliant
            FROM public.proofpoint_cmdb_compliance
            WHERE sync_run_id = (SELECT MAX(sync_run_id) FROM public.proofpoint_cmdb_compliance)
        """)
        print(f"\n  proofpoint_cmdb_compliance (latest sync):")
        for k, v in r[0].items():
            print(f"     {k:20s} {v:,}")
    except Exception as e:
        print(f"  proofpoint failed: {e}")

    # SentinelOne via v_s1_compliance_latest
    try:
        cols = fetch(cur, """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = 'v_s1_compliance_latest' ORDER BY ordinal_position
        """)
        print(f"\n  v_s1_compliance_latest columns: {[c['column_name'] for c in cols]}")
        r = fetch(cur, 'SELECT COUNT(*) AS n FROM public.v_s1_compliance_latest')
        print(f"     total rows: {r[0]['n']:,}")
    except Exception as e:
        print(f"  s1 view failed: {e}")

    # Umbrella via v_umb_compliance_latest
    try:
        cols = fetch(cur, """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = 'v_umb_compliance_latest' ORDER BY ordinal_position
        """)
        print(f"\n  v_umb_compliance_latest columns: {[c['column_name'] for c in cols]}")
        r = fetch(cur, 'SELECT COUNT(*) AS n FROM public.v_umb_compliance_latest')
        print(f"     total rows: {r[0]['n']:,}")
    except Exception as e:
        print(f"  umb view failed: {e}")

    # =================== 4) Best-match check: look for tables with values close to 5,028 / 4,710 =========
    print()
    print("=" * 100)
    print("  WHICH TABLE MATCHES THE DASHBOARD NUMBERS?")
    print("=" * 100)
    targets = {
        "CMDB WORKSTATIONS": 5028,
        "CLIENT INSTALLED": 4710,
        "NOT INSTALLED": 291,
        "Windows": 4054,
        "macOS": 931,
        "No OS": 43,
        "COMPLIANT": 4521,
        "VER. OUTDATED": 189,
        "NOT PROTECTED": 27,
        "NO CMDB MATCH": 260,
    }
    print("  Target tile values:")
    for k, v in targets.items():
        print(f"     {k:20s} {v:,}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
