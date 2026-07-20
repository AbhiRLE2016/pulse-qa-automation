import os
"""Find what data corresponds to Windows Servers Appliance and Mac OS Server (On-Prem).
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
    print(" 1) MAC / DARWIN / OSX rows in public.assets")
    print("=" * 80)
    rows = fetch(cur, """
        SELECT type, hosted_at, geo, os, COUNT(*) AS n
        FROM public.assets
        WHERE deleted_at IS NULL
          AND (LOWER(COALESCE(type,'')) LIKE '%%mac%%'
            OR LOWER(COALESCE(os,''))   LIKE '%%mac%%'
            OR LOWER(COALESCE(os,''))   LIKE '%%darwin%%'
            OR LOWER(COALESCE(os,''))   LIKE '%%osx%%')
        GROUP BY 1,2,3,4
        ORDER BY n DESC LIMIT 30
    """)
    print(f"  matches: {len(rows)}")
    for r in rows:
        print(f"    type={r['type']!r:25} hosted_at={r['hosted_at']!r:15} geo={r['geo']!r:12} os={(r['os'] or '')[:30]:30} n={r['n']}")

    print()
    print("=" * 80)
    print(" 2) Appliance candidates in public.assets")
    print("=" * 80)
    rows = fetch(cur, """
        SELECT type, hosted_at, geo, COUNT(*) AS n
        FROM public.assets
        WHERE deleted_at IS NULL
          AND LOWER(COALESCE(type,'')) LIKE '%%appliance%%'
        GROUP BY 1,2,3
        ORDER BY n DESC LIMIT 30
    """)
    print(f"  matches by type ILIKE %appliance%: {len(rows)}")
    for r in rows:
        print(f"    type={r['type']!r:30} hosted_at={r['hosted_at']!r:15} geo={r['geo']!r:12} n={r['n']}")

    # cmdb_servers might use a different label
    print()
    print("=" * 80)
    print(" 3) cmdb_servers — distinct type values")
    print("=" * 80)
    rows = fetch(cur, """
        SELECT COALESCE(type, '(null)') AS type, COALESCE(hosted_at, '(null)') AS hosted_at,
               COALESCE(discovered_location, '(null)') AS discovered_location, COUNT(*) AS n
        FROM public.cmdb_servers
        WHERE deleted_at IS NULL
        GROUP BY 1,2,3
        ORDER BY n DESC LIMIT 30
    """)
    for r in rows:
        print(f"    type={r['type']!r:30} hosted_at={r['hosted_at']!r:15} loc={r['discovered_location']!r:12} n={r['n']}")

    # check if cmdb_servers has Mac or appliance
    print()
    print("=" * 80)
    print(" 4) cmdb_servers — Mac/appliance candidates")
    print("=" * 80)
    rows = fetch(cur, """
        SELECT type, hosted_at, discovered_location, operating_system, COUNT(*) AS n
        FROM public.cmdb_servers
        WHERE deleted_at IS NULL
          AND (LOWER(COALESCE(type,'')) LIKE '%%mac%%'
            OR LOWER(COALESCE(type,'')) LIKE '%%appliance%%'
            OR LOWER(COALESCE(operating_system,'')) LIKE '%%mac%%'
            OR LOWER(COALESCE(operating_system,'')) LIKE '%%appliance%%')
        GROUP BY 1,2,3,4
        ORDER BY n DESC LIMIT 30
    """)
    print(f"  matches: {len(rows)}")
    for r in rows:
        print(f"    type={r['type']!r:30} hosted_at={r['hosted_at']!r:15} loc={r['discovered_location']!r:15} os={(r['operating_system'] or '')[:25]:25} n={r['n']}")

    cur.close()
    conn.close()

if __name__ == "__main__":
    main()
