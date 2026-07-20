import os
"""Explore distinct values of type and hosted_at in public.assets,
and check what's in cmdb_workstations_new for the workstation rows.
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

def fetch(cur, sql, params=None):
    cur.execute(sql, params or ())
    return cur.fetchall()

def main():
    conn = psycopg2.connect(**CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    print("=" * 80)
    print(" public.assets — distinct (type, hosted_at) pairs (active only)")
    print("=" * 80)
    rows = fetch(cur, """
        SELECT
          COALESCE(type, '(null)')      AS type,
          COALESCE(hosted_at, '(null)') AS hosted_at,
          COALESCE(geo, '(null)')       AS geo,
          COUNT(*)                      AS n
        FROM public.assets
        WHERE deleted_at IS NULL
        GROUP BY type, hosted_at, geo
        ORDER BY n DESC
    """)
    print(f"\n  {'type':<25} {'hosted_at':<25} {'geo':<12} count")
    print(f"  {'-'*25} {'-'*25} {'-'*12} -----")
    for r in rows:
        print(f"  {r['type'][:25]:<25} {r['hosted_at'][:25]:<25} {r['geo'][:12]:<12} {r['n']:>5,}")

    print()
    print("=" * 80)
    print(" public.cmdb_workstations_new — distinct asset_class values (active)")
    print("=" * 80)
    # Check column existence first
    cols = fetch(cur, """
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'cmdb_workstations_new'
        ORDER BY ordinal_position
    """)
    print(f"\n  columns: {[c['column_name'] for c in cols]}")

    rows = fetch(cur, """
        SELECT COALESCE(asset_class, '(null)') AS asset_class,
               COALESCE(discovered_location, '(null)') AS discovered_location,
               COUNT(*) AS n
        FROM public.cmdb_workstations_new
        GROUP BY asset_class, discovered_location
        ORDER BY n DESC LIMIT 25
    """)
    print(f"\n  {'asset_class':<30} {'discovered_location':<24} count")
    print(f"  {'-'*30} {'-'*24} -----")
    for r in rows:
        print(f"  {r['asset_class'][:30]:<30} {r['discovered_location'][:24]:<24} {r['n']:>5,}")

    # Also check if there's a server-equivalent breakdown in cmdb_servers
    print()
    print("=" * 80)
    print(" public.cmdb_servers — distinct (asset_class, discovered_location)")
    print("=" * 80)
    cols2 = fetch(cur, """
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'cmdb_servers'
        ORDER BY ordinal_position
    """)
    col_names = [c['column_name'] for c in cols2]
    print(f"\n  columns: {col_names}")
    if 'asset_class' in col_names:
        rows = fetch(cur, """
            SELECT COALESCE(asset_class, '(null)') AS asset_class,
                   COALESCE(discovered_location, '(null)') AS discovered_location,
                   COUNT(*) AS n
            FROM public.cmdb_servers
            GROUP BY asset_class, discovered_location
            ORDER BY n DESC LIMIT 30
        """)
        print(f"\n  {'asset_class':<35} {'discovered_location':<24} count")
        print(f"  {'-'*35} {'-'*24} -----")
        for r in rows:
            print(f"  {r['asset_class'][:35]:<35} {r['discovered_location'][:24]:<24} {r['n']:>5,}")

    cur.close()
    conn.close()

if __name__ == "__main__":
    main()
