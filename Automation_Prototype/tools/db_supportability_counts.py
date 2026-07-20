import os
"""
Validate Supportability Dashboard counts from public.assets.

Read-only SELECTs only. Buckets are computed dynamically from CURRENT_DATE.

Sections:
  A. OS Supportability counts — by geo / asset_class / bucket
  B. Hardware Supportability counts — by geo / asset_class / bucket
  C. Totals (overall and by geo)
  D. Sample 3 rows per geo for sanity
  E. Specific Windows 11 Enterprise / 10.0.26200 deep-dive

Bucket definitions (computed from os_end_of_support_at OR model_end_of_support_at):
  Out of Support   end_of_support < CURRENT_DATE
  1-3 Months       CURRENT_DATE  <= end_of_support < CURRENT_DATE + 3 months
  3-12 Months      CURRENT_DATE + 3 months <= end_of_support < CURRENT_DATE + 12 months
  1+ Years         CURRENT_DATE + 12 months <= end_of_support < CURRENT_DATE + 24 months
  2+ Years         end_of_support >= CURRENT_DATE + 24 months
  Unknown          end_of_support IS NULL

Active filter: deleted_at IS NULL.
"""
import sys
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv
load_dotenv()

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CFG = dict(
    host=os.getenv("DB_HOST", ""),
    port=5432,
    dbname=os.getenv("DB_NAME", "data-ingestion"),
    user=os.getenv("DB_USER", ""),
    password=os.getenv("DB_PASSWORD", ""),
    sslmode="require",
    connect_timeout=15,
)

BUCKET_CASE = """
    CASE
      WHEN {col} IS NULL THEN 'Unknown'
      WHEN {col} <  CURRENT_DATE THEN 'Out of Support'
      WHEN {col} <  CURRENT_DATE + INTERVAL '3 months'  THEN '1-3 Months'
      WHEN {col} <  CURRENT_DATE + INTERVAL '12 months' THEN '3-12 Months'
      WHEN {col} <  CURRENT_DATE + INTERVAL '24 months' THEN '1+ Years'
      ELSE '2+ Years'
    END
"""

# Stable display order for buckets
BUCKET_ORDER = ["Out of Support", "1-3 Months", "3-12 Months", "1+ Years", "2+ Years", "Unknown"]


def fetch(cur, sql, params=None):
    cur.execute(sql, params or ())
    return cur.fetchall()


def print_grouped_table(rows, supportability_type):
    """Print rows in the format: geo | supportability_type | asset_class | bucket | asset_count"""
    print(f"\n  geo            | type     | asset_class           | bucket         | count")
    print(f"  {'-'*15} | {'-'*8} | {'-'*21} | {'-'*14} | -----")
    last_geo = None
    last_class = None
    for r in rows:
        geo = (r["geo"] or "(null)")[:15]
        cls = (r["asset_class"] or "(null)")[:21]
        bkt = r["bucket"]
        # Light visual grouping: blank geo/class on repeats
        geo_d = geo if geo != last_geo else ""
        cls_d = cls if (cls != last_class or geo != last_geo) else ""
        print(f"  {geo_d:<15} | {supportability_type:<8} | {cls_d:<21} | {bkt:<14} | {r['n']:>5,}")
        last_geo = geo
        last_class = cls


def main():
    print("Connecting (read-only)...")
    conn = psycopg2.connect(**CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    # --- 0. Snapshot: today + total active asset count ---
    sysinfo = fetch(cur, "SELECT CURRENT_DATE AS today, "
                         "(SELECT COUNT(*) FROM public.assets WHERE deleted_at IS NULL) AS active_assets, "
                         "(SELECT COUNT(*) FROM public.assets) AS all_assets")
    print(f"\n  CURRENT_DATE: {sysinfo[0]['today']}")
    print(f"  Total assets (all):              {sysinfo[0]['all_assets']:>7,}")
    print(f"  Active assets (deleted_at IS NULL): {sysinfo[0]['active_assets']:>7,}")

    # ===================================================================
    # A. OS Supportability — by geo, asset class, bucket
    # ===================================================================
    print("\n" + "=" * 92)
    print(" A) OS SUPPORTABILITY — grouped by geo / asset_class / bucket")
    print("=" * 92)

    sql_os = f"""
        WITH bucketed AS (
          SELECT
            COALESCE(geo, '(unknown)')  AS geo,
            COALESCE(type, '(unknown)') AS asset_class,
            {BUCKET_CASE.format(col='os_end_of_support_at')} AS bucket
          FROM public.assets
          WHERE deleted_at IS NULL
        )
        SELECT geo, asset_class, bucket, COUNT(*) AS n,
               CASE bucket
                 WHEN 'Out of Support' THEN 1 WHEN '1-3 Months' THEN 2
                 WHEN '3-12 Months' THEN 3 WHEN '1+ Years' THEN 4
                 WHEN '2+ Years' THEN 5 WHEN 'Unknown' THEN 6
               END AS bsort
        FROM bucketed
        GROUP BY geo, asset_class, bucket
        ORDER BY geo, asset_class, bsort
    """
    os_rows = fetch(cur, sql_os)
    print_grouped_table(os_rows, "OS")

    # OS subtotals by geo+bucket
    sql_os_geo = f"""
        SELECT
          COALESCE(geo, '(unknown)') AS geo,
          {BUCKET_CASE.format(col='os_end_of_support_at')} AS bucket,
          COUNT(*) AS n
        FROM public.assets
        WHERE deleted_at IS NULL
        GROUP BY 1, 2
        ORDER BY 1, 2
    """
    os_geo = fetch(cur, sql_os_geo)
    print("\n  OS subtotals by geo + bucket:")
    print(f"\n  geo            | bucket         | count")
    print(f"  {'-'*15} | {'-'*14} | -----")
    for r in sorted(os_geo, key=lambda x: (x["geo"], BUCKET_ORDER.index(x["bucket"]) if x["bucket"] in BUCKET_ORDER else 9)):
        print(f"  {r['geo']:<15} | {r['bucket']:<14} | {r['n']:>5,}")

    # ===================================================================
    # B. Hardware Supportability — by geo, asset class, bucket
    # ===================================================================
    print("\n" + "=" * 92)
    print(" B) HARDWARE SUPPORTABILITY — grouped by geo / asset_class / bucket")
    print("=" * 92)

    sql_hw = f"""
        WITH bucketed AS (
          SELECT
            COALESCE(geo, '(unknown)')  AS geo,
            COALESCE(type, '(unknown)') AS asset_class,
            {BUCKET_CASE.format(col='model_end_of_support_at')} AS bucket
          FROM public.assets
          WHERE deleted_at IS NULL
        )
        SELECT geo, asset_class, bucket, COUNT(*) AS n,
               CASE bucket
                 WHEN 'Out of Support' THEN 1 WHEN '1-3 Months' THEN 2
                 WHEN '3-12 Months' THEN 3 WHEN '1+ Years' THEN 4
                 WHEN '2+ Years' THEN 5 WHEN 'Unknown' THEN 6
               END AS bsort
        FROM bucketed
        GROUP BY geo, asset_class, bucket
        ORDER BY geo, asset_class, bsort
    """
    hw_rows = fetch(cur, sql_hw)
    print_grouped_table(hw_rows, "Hardware")

    # Hardware subtotals by geo+bucket
    sql_hw_geo = f"""
        SELECT
          COALESCE(geo, '(unknown)') AS geo,
          {BUCKET_CASE.format(col='model_end_of_support_at')} AS bucket,
          COUNT(*) AS n
        FROM public.assets
        WHERE deleted_at IS NULL
        GROUP BY 1, 2
        ORDER BY 1, 2
    """
    hw_geo = fetch(cur, sql_hw_geo)
    print("\n  Hardware subtotals by geo + bucket:")
    print(f"\n  geo            | bucket         | count")
    print(f"  {'-'*15} | {'-'*14} | -----")
    for r in sorted(hw_geo, key=lambda x: (x["geo"], BUCKET_ORDER.index(x["bucket"]) if x["bucket"] in BUCKET_ORDER else 9)):
        print(f"  {r['geo']:<15} | {r['bucket']:<14} | {r['n']:>5,}")

    # ===================================================================
    # C. Totals across the whole population
    # ===================================================================
    print("\n" + "=" * 92)
    print(" C) TOTALS")
    print("=" * 92)
    for label, col in [("OS Supportability", "os_end_of_support_at"),
                       ("Hardware Supportability", "model_end_of_support_at")]:
        sql = f"""
            WITH bucketed AS (
              SELECT {BUCKET_CASE.format(col=col)} AS bucket
              FROM public.assets WHERE deleted_at IS NULL
            )
            SELECT bucket, COUNT(*) AS n,
                   CASE bucket
                     WHEN 'Out of Support' THEN 1 WHEN '1-3 Months' THEN 2
                     WHEN '3-12 Months' THEN 3 WHEN '1+ Years' THEN 4
                     WHEN '2+ Years' THEN 5 WHEN 'Unknown' THEN 6
                   END AS bsort
            FROM bucketed
            GROUP BY bucket
            ORDER BY bsort
        """
        rows = fetch(cur, sql)
        total = sum(r["n"] for r in rows)
        print(f"\n  {label} (active assets, total = {total:,})")
        print(f"  {'-'*40}")
        for r in rows:
            pct = (r["n"] / total * 100) if total else 0
            print(f"     {r['bucket']:<14}  {r['n']:>6,}  ({pct:5.1f}%)")

    # ===================================================================
    # D. Sample 3 rows per geo
    # ===================================================================
    print("\n" + "=" * 92)
    print(" D) SAMPLE ROWS — 3 per geo")
    print("=" * 92)
    geos = fetch(cur, "SELECT DISTINCT COALESCE(geo, '(unknown)') AS geo FROM public.assets WHERE deleted_at IS NULL ORDER BY 1")
    for g in geos:
        geo_val = g["geo"]
        # Handle NULL case for sampling
        if geo_val == "(unknown)":
            samples = fetch(cur, """
                SELECT name, type, os, geo, os_end_of_support_at, model_end_of_support_at,
                       is_os_supported, is_model_supported
                FROM public.assets
                WHERE deleted_at IS NULL AND geo IS NULL
                LIMIT 3
            """)
        else:
            samples = fetch(cur, """
                SELECT name, type, os, geo, os_end_of_support_at, model_end_of_support_at,
                       is_os_supported, is_model_supported
                FROM public.assets
                WHERE deleted_at IS NULL AND geo = %s
                LIMIT 3
            """, (geo_val,))
        print(f"\n  geo = '{geo_val}' ({len(samples)} samples):")
        for s in samples:
            print(f"     - {s['name'][:35]:<35} | {s['type'][:20] if s['type'] else '':20} | "
                  f"OS={s['os'][:25] if s['os'] else '':25} | "
                  f"OS-EoS={str(s['os_end_of_support_at'])[:10]} | "
                  f"HW-EoS={str(s['model_end_of_support_at'])[:10]}")

    # ===================================================================
    # E. Windows 11 Enterprise / 10.0.26200 deep dive
    # ===================================================================
    print("\n" + "=" * 92)
    print(" E) WINDOWS 11 ENTERPRISE / 10.0.26200 deep dive")
    print("=" * 92)

    # public.assets does NOT have a dedicated os_version column — search inside `os`
    print("\n  -- E1. public.assets: rows where os ILIKE '%Windows 11 Enterprise%' --")
    sql_w11 = """
        SELECT
          COALESCE(geo, '(unknown)')    AS geo,
          COALESCE(type, '(unknown)')   AS asset_class,
          os,
          os_end_of_support_at,
          COUNT(*)                      AS n
        FROM public.assets
        WHERE deleted_at IS NULL
          AND os ILIKE %s
        GROUP BY 1,2,3,4
        ORDER BY 5 DESC
    """
    w11_assets = fetch(cur, sql_w11, ("%Windows 11 Enterprise%",))
    total_w11 = sum(r["n"] for r in w11_assets)
    print(f"  Total assets matching: {total_w11:,}")
    if w11_assets:
        print(f"\n  geo         | asset_class       | os                              | os_eos       | count")
        print(f"  {'-'*11} | {'-'*17} | {'-'*32} | {'-'*12} | -----")
        for r in w11_assets[:25]:
            eos = str(r["os_end_of_support_at"])[:12] if r["os_end_of_support_at"] else "(null)"
            print(f"  {r['geo'][:11]:<11} | {r['asset_class'][:17]:<17} | {(r['os'] or '')[:32]:<32} | {eos:<12} | {r['n']:>5,}")
    else:
        print("  No matching rows in public.assets — os column does not include the literal 'Windows 11 Enterprise'.")

    # cmdb_workstations_new has explicit os_version column — that's where '10.0.26200' lives
    print("\n  -- E2. public.cmdb_workstations_new: rows with os_version = '10.0.26200' --")
    sql_ver = """
        SELECT
          COUNT(*) AS n_total,
          MIN(os_end_of_support_at) AS earliest_eos,
          MAX(os_end_of_support_at) AS latest_eos
        FROM public.cmdb_workstations_new
        WHERE os_version = %s
    """
    try:
        ver_summary = fetch(cur, sql_ver, ("10.0.26200",))
        n = ver_summary[0]["n_total"]
        print(f"  Total rows with os_version='10.0.26200': {n:,}")
        if n > 0:
            print(f"  os_end_of_support_at range: {ver_summary[0]['earliest_eos']}  →  {ver_summary[0]['latest_eos']}")

            # Geo distribution
            sql_geo_w11 = """
                SELECT
                  COALESCE(location, '(unknown)') AS location,
                  COALESCE(discovered_location, '(unknown)') AS discovered_location,
                  COUNT(*) AS n
                FROM public.cmdb_workstations_new
                WHERE os_version = %s
                GROUP BY 1, 2
                ORDER BY 3 DESC
            """
            geo_dist = fetch(cur, sql_geo_w11, ("10.0.26200",))
            print(f"\n  Geo distribution (cmdb_workstations_new):")
            print(f"  location              | discovered_location | count")
            print(f"  {'-'*21} | {'-'*19} | -----")
            for g in geo_dist[:15]:
                print(f"  {g['location'][:21]:<21} | {g['discovered_location'][:19]:<19} | {g['n']:>5,}")

            # Calculated bucket
            sql_bucket = f"""
                WITH bucketed AS (
                  SELECT {BUCKET_CASE.format(col='os_end_of_support_at')} AS bucket
                  FROM public.cmdb_workstations_new WHERE os_version = %s
                )
                SELECT bucket, COUNT(*) AS n FROM bucketed GROUP BY bucket ORDER BY n DESC
            """
            bucket_dist = fetch(cur, sql_bucket, ("10.0.26200",))
            print(f"\n  Calculated supportability bucket for os_version='10.0.26200':")
            for b in bucket_dist:
                print(f"     {b['bucket']:<16}  {b['n']:>5,}")
    except Exception as e:
        print(f"  Query failed: {type(e).__name__}: {e}")

    # And cross-reference: do any rows in public.assets share the same hostnames as cmdb_workstations_new w/ that os_version?
    print("\n  -- E3. cross-reference: how many of those workstations exist in public.assets? --")
    try:
        sql_xref = """
            SELECT COUNT(*) AS n_in_assets,
                   COUNT(*) FILTER (WHERE a.deleted_at IS NULL) AS n_active_in_assets
            FROM public.cmdb_workstations_new w
            JOIN public.assets a ON LOWER(a.name) = LOWER(w.name)
            WHERE w.os_version = %s
        """
        # cmdb_workstations_new column name varies — try `name`, fall back gracefully
        xref = fetch(cur, sql_xref, ("10.0.26200",))
        print(f"  Match by name: {xref[0]['n_in_assets']:,} total, {xref[0]['n_active_in_assets']:,} active")
    except Exception as e:
        print(f"  Cross-reference failed (column name may differ): {type(e).__name__}: {e}")

    cur.close()
    conn.close()
    print("\nDone. Connection closed.")


if __name__ == "__main__":
    main()
