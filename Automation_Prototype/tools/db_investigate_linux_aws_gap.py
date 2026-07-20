import os
"""
Investigate why public.assets Linux/AWS/us&ca = 353 but dashboard says 593.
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

    # ============================================================
    # 1. public.assets — distinct (type, hosted_at) for us&ca
    # ============================================================
    print("=" * 100)
    print(" 1) public.assets — distinct (type, hosted_at) for us&ca")
    print("=" * 100)
    rows = fetch(cur, """
        SELECT
          COALESCE(type, '(null)')                                            AS type,
          COALESCE(hosted_at, '(null)')                                       AS hosted_at,
          COUNT(*)                                                            AS total,
          COUNT(*) FILTER (WHERE LOWER(COALESCE(os,'')) LIKE '%%linux%%'
                                  OR LOWER(COALESCE(os,'')) LIKE '%%ubuntu%%'
                                  OR LOWER(COALESCE(os,'')) LIKE '%%alma%%'
                                  OR LOWER(COALESCE(os,'')) LIKE '%%redhat%%'
                                  OR LOWER(COALESCE(os,'')) LIKE '%%rhel%%'
                                  OR LOWER(COALESCE(os,'')) LIKE '%%centos%%'
                                  OR LOWER(COALESCE(os,'')) LIKE '%%amazon linux%%')  AS linux_os_count,
          COUNT(*) FILTER (WHERE os_end_of_support_at IS NULL)                 AS null_eos,
          COUNT(*) FILTER (WHERE os_end_of_support_at IS NOT NULL)             AS non_null_eos
        FROM public.assets
        WHERE deleted_at IS NULL AND geo = 'us&ca'
        GROUP BY type, hosted_at
        ORDER BY total DESC
    """)
    print(f"  {'type':<28} {'hosted_at':<15} {'total':>7} {'linux_os':>10} {'null_eos':>10} {'non_null':>10}")
    print(f"  {'-'*28} {'-'*15} {'-'*7} {'-'*10} {'-'*10} {'-'*10}")
    for r in rows:
        print(f"  {r['type'][:28]:<28} {r['hosted_at'][:15]:<15} {r['total']:>7,} {r['linux_os_count']:>10,} {r['null_eos']:>10,} {r['non_null_eos']:>10,}")

    # ============================================================
    # 2. AWS/Linux variants in public.assets where hosted_at isn't exactly 'AWS'
    # ============================================================
    print()
    print("=" * 100)
    print(" 2) Linux/AWS variants in public.assets — hosted_at not exactly 'AWS'")
    print("=" * 100)
    rows = fetch(cur, """
        SELECT
          COALESCE(type, '(null)')                AS type,
          COALESCE(hosted_at, '(null)')           AS hosted_at,
          COALESCE(os, '(null)')                  AS os,
          geo,
          COUNT(*)                                AS n
        FROM public.assets
        WHERE deleted_at IS NULL
          AND geo = 'us&ca'
          AND (LOWER(COALESCE(hosted_at,'')) LIKE '%%aws%%'
            OR LOWER(COALESCE(hosted_at,'')) LIKE '%%amazon%%'
            OR LOWER(COALESCE(hosted_at,'')) LIKE '%%ec2%%'
            OR LOWER(COALESCE(os,''))        LIKE '%%amazon%%'
            OR LOWER(COALESCE(os,''))        LIKE '%%aws%%')
          AND hosted_at <> 'AWS'
        GROUP BY type, hosted_at, os, geo
        ORDER BY n DESC LIMIT 30
    """)
    print(f"  matches: {len(rows)}")
    for r in rows:
        print(f"    type={r['type']!r:25} hosted_at={r['hosted_at']!r:15} os={r['os'][:30]!r:30} n={r['n']}")

    # ============================================================
    # 3. Linux assets in public.assets where type is not exactly 'Linux Server'
    # ============================================================
    print()
    print("=" * 100)
    print(" 3) Linux-OS rows in public.assets where type is not 'Linux Server'")
    print("=" * 100)
    rows = fetch(cur, """
        SELECT
          COALESCE(type, '(null)')      AS type,
          COALESCE(hosted_at, '(null)') AS hosted_at,
          COALESCE(os, '(null)')        AS os,
          COUNT(*)                       AS n
        FROM public.assets
        WHERE deleted_at IS NULL
          AND geo = 'us&ca'
          AND (LOWER(COALESCE(os,'')) LIKE '%%linux%%'
            OR LOWER(COALESCE(os,'')) LIKE '%%ubuntu%%'
            OR LOWER(COALESCE(os,'')) LIKE '%%amazon linux%%'
            OR LOWER(COALESCE(os,'')) LIKE '%%alma%%'
            OR LOWER(COALESCE(os,'')) LIKE '%%rhel%%'
            OR LOWER(COALESCE(os,'')) LIKE '%%redhat%%'
            OR LOWER(COALESCE(os,'')) LIKE '%%centos%%')
          AND type <> 'Linux Server'
        GROUP BY type, hosted_at, os
        ORDER BY n DESC LIMIT 30
    """)
    print(f"  matches: {len(rows)}")
    for r in rows:
        print(f"    type={r['type']!r:30} hosted_at={r['hosted_at']!r:15} os={r['os'][:30]!r:32} n={r['n']}")

    # ============================================================
    # 4. Side-by-side: public.assets vs public.cmdb_servers, US&CA
    # ============================================================
    print()
    print("=" * 100)
    print(" 4) public.assets vs public.cmdb_servers — US&CA")
    print("=" * 100)
    a_rows = fetch(cur, """
        SELECT COALESCE(type, '(null)') AS type, COALESCE(hosted_at, '(null)') AS hosted_at, COUNT(*) AS n
        FROM public.assets
        WHERE deleted_at IS NULL AND geo = 'us&ca'
        GROUP BY 1,2
    """)
    s_rows = fetch(cur, """
        SELECT COALESCE(type, '(null)') AS type, COALESCE(hosted_at, '(null)') AS hosted_at, COUNT(*) AS n
        FROM public.cmdb_servers
        WHERE deleted_at IS NULL AND discovered_location = 'US&CA'
        GROUP BY 1,2
    """)
    a_map = {(r['type'], r['hosted_at']): r['n'] for r in a_rows}
    s_map = {(r['type'], r['hosted_at']): r['n'] for r in s_rows}
    keys = sorted(set(a_map) | set(s_map), key=lambda k: -(s_map.get(k,0) + a_map.get(k,0)))
    print(f"  {'type':<28} {'hosted_at':<15} {'public.assets':>14} {'cmdb_servers':>14} {'diff':>8}")
    print(f"  {'-'*28} {'-'*15} {'-'*14} {'-'*14} {'-'*8}")
    total_a = total_s = 0
    for k in keys:
        a = a_map.get(k, 0); s = s_map.get(k, 0)
        total_a += a; total_s += s
        print(f"  {k[0][:28]:<28} {k[1][:15]:<15} {a:>14,} {s:>14,} {s-a:>+8,}")
    print(f"  {'TOTAL':<28} {'':<15} {total_a:>14,} {total_s:>14,} {total_s-total_a:>+8,}")

    # ============================================================
    # 5. cmdb_servers columns — does it have a pre-classified field?
    # ============================================================
    print()
    print("=" * 100)
    print(" 5) cmdb_servers — search for a pre-classified asset_class / category column")
    print("=" * 100)
    cols = fetch(cur, """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'cmdb_servers'
        ORDER BY ordinal_position
    """)
    interesting = [c for c in cols if any(
        kw in c['column_name'].lower() for kw in
        ['class', 'category', 'group', 'kind', 'tier', 'role', 'flavor']
    )]
    print(f"  Likely-classification columns: {[(c['column_name'], c['data_type']) for c in interesting]}")
    print(f"\n  All cmdb_servers columns ({len(cols)}): {[c['column_name'] for c in cols]}")

    # If we found classification columns, show distinct values per them
    for c in interesting:
        col = c['column_name']
        try:
            rows = fetch(cur, f"""
                SELECT COALESCE({col}::text, '(null)') AS v, COUNT(*) AS n
                FROM public.cmdb_servers WHERE deleted_at IS NULL AND discovered_location = 'US&CA'
                GROUP BY 1 ORDER BY n DESC LIMIT 15
            """)
            print(f"\n  Distinct values in cmdb_servers.{col} (US&CA, active):")
            for r in rows:
                print(f"     {r['v'][:60]:<60} {r['n']:>6,}")
        except Exception as e:
            print(f"\n  could not enumerate {col}: {e}")

    # ============================================================
    # 6. Try to reproduce dashboard "Linux Instances AWS" = 593 from cmdb_servers
    # ============================================================
    print()
    print("=" * 100)
    print(" 6) Reproduce dashboard Linux Instances AWS = 593 from cmdb_servers (US&CA)")
    print("=" * 100)

    # Direct: type='Linux Server' AND hosted_at='AWS'
    rows = fetch(cur, """
        SELECT COUNT(*) AS n,
               COUNT(*) FILTER (WHERE os_end_of_support_at IS NULL)     AS null_eos,
               COUNT(*) FILTER (WHERE os_end_of_support_at IS NOT NULL) AS non_null_eos
        FROM public.cmdb_servers
        WHERE deleted_at IS NULL
          AND discovered_location = 'US&CA'
          AND type = 'Linux Server'
          AND hosted_at = 'AWS'
    """)
    r = rows[0]
    print(f"  cmdb_servers WHERE type='Linux Server' AND hosted_at='AWS' AND discovered_location='US&CA' AND deleted_at IS NULL:")
    print(f"     total: {r['n']:,}")
    print(f"     null EoS: {r['null_eos']:,}")
    print(f"     non-null EoS: {r['non_null_eos']:,}")

    # Without deleted_at filter (in case dashboard includes soft-deleted)
    rows = fetch(cur, """
        SELECT COUNT(*) AS n
        FROM public.cmdb_servers
        WHERE discovered_location = 'US&CA' AND type = 'Linux Server' AND hosted_at = 'AWS'
    """)
    print(f"  same WITHOUT deleted_at filter: {rows[0]['n']:,}")

    cur.close()
    conn.close()
    print("\nDone (read-only).")


if __name__ == "__main__":
    main()
