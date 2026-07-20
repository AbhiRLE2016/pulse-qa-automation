import os
"""
Reproduce the Supportability Matrix (OS + Hardware) from the dashboard:
  Asset Class x Bucket pivot, filtered per location.

Geo filter values: US&CA, Australia, UK, INTL.
INTL = anything that's not us&ca/australia/UK.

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

# Bucket order for display
BUCKETS = ["Out of Support", "1-3 Months", "3-12 Months", "1+ Years", "2+ Years"]

# Asset class display order (matches dashboard)
OS_CLASS_ORDER = [
    "Windows Servers (On-Prem)",
    "Windows Instances (Cloud)",
    "Windows Servers Appliance",
    "Linux Servers (On-Prem)",
    "Linux Servers (InVia)",
    "Linux Instances Oracle",
    "Linux Instances AWS",
    "Linux Servers Appliance",
    "iSeries Servers (On-Prem)",
    "ESXi Hosts (On-Prem)",
    "AIX Servers (On-Prem)",
    "Mac OS Server (On-Prem)",
    "SYNTAX Servers",
    "Windows Workstations",
    "MAC Workstations",
]

HW_CLASS_ORDER = [
    "Windows Servers (On-Prem)",
    "Windows Servers Appliance",
    "Linux Servers (On-Prem)",
    "Linux Servers (InVia)",
    "Linux Servers Appliance",
    "iSeries Servers (On-Prem)",
    "ESXi Hosts (On-Prem)",
    "AIX Servers (On-Prem)",
    "Mac OS Server (On-Prem)",
    "SYNTAX Servers",
    "Windows Workstations",
    "MAC Workstations",
    "Networking Devices",
]

# Geo filter SQL — one entry per dashboard label
GEO_FILTERS = {
    "US&CA":     "geo = 'us&ca'",
    "Australia": "geo = 'australia'",
    "UK":        "geo = 'UK'",
    "INTL":      "(geo NOT IN ('us&ca','australia','UK') OR geo IS NULL)",
}

# The shared CTE template that normalizes server + workstation rows
# into a common {geo, asset_class, os_eos, hw_eos} shape.
ASSETS_NORMALIZED_CTE = """
  -- 1) Servers + networking from public.assets
  SELECT
    a.geo,
    CASE
      WHEN a.type = 'Windows Server' AND a.hosted_at IS NULL                        THEN 'Windows Servers (On-Prem)'
      WHEN a.type = 'Windows Server' AND a.hosted_at IN ('AWS','Azure','EQUINIX')   THEN 'Windows Instances (Cloud)'
      WHEN a.type = 'Linux Server'   AND a.hosted_at IS NULL                        THEN 'Linux Servers (On-Prem)'
      WHEN a.type = 'Linux Server'   AND a.hosted_at = 'AWS'                        THEN 'Linux Instances AWS'
      WHEN a.type = 'Linux Server'   AND a.hosted_at = 'Oracle'                     THEN 'Linux Instances Oracle'
      WHEN a.type = 'Linux Server'   AND a.hosted_at = 'InVia'                      THEN 'Linux Servers (InVia)'
      WHEN a.type = 'Linux Server'   AND a.hosted_at = 'SYNTAX'                     THEN 'SYNTAX Servers'
      WHEN a.type = 'iSeries'                                                       THEN 'iSeries Servers (On-Prem)'
      WHEN a.type IN ('ESX Server','VMware vCenter Server Obj')                     THEN 'ESXi Hosts (On-Prem)'
      WHEN a.type = 'AIX Server'                                                    THEN 'AIX Servers (On-Prem)'
      WHEN a.type IN ('Netgear','Citrix Netscaler','Storage Array')                 THEN 'Networking Devices'
      ELSE NULL  -- unmapped; counted under "other"
    END AS asset_class,
    a.os_end_of_support_at    AS os_eos,
    a.model_end_of_support_at AS hw_eos
  FROM public.assets a
  WHERE a.deleted_at IS NULL

  UNION ALL

  -- 2) Workstations from public.cmdb_workstations_new
  SELECT
    CASE
      WHEN w.discovered_location = 'US&CA'     THEN 'us&ca'
      WHEN w.discovered_location = 'Australia' THEN 'australia'
      WHEN w.discovered_location = 'UK'        THEN 'UK'
      WHEN w.discovered_location IN ('ASIA','INTL') THEN 'Asia'
      ELSE w.discovered_location
    END AS geo,
    CASE
      WHEN w.asset_class = 'Computer' AND COALESCE(w.os_type,'') ILIKE '%%windows%%' THEN 'Windows Workstations'
      WHEN w.asset_class = 'Computer' AND (COALESCE(w.os_type,'') ILIKE '%%mac%%' OR COALESCE(w.os_type,'') ILIKE '%%osx%%') THEN 'MAC Workstations'
      WHEN w.asset_class = 'Computer'                                                 THEN 'Windows Workstations'  -- default Computer to Windows if os_type empty
      ELSE NULL
    END AS asset_class,
    w.os_end_of_support_at    AS os_eos,
    w.model_end_of_support_at AS hw_eos
  FROM public.cmdb_workstations_new w
  WHERE w.deleted_at IS NULL
"""

BUCKET_CASE = """
CASE
  WHEN {col} IS NULL                                                THEN 'Unknown'
  WHEN {col} <  CURRENT_DATE                                        THEN 'Out of Support'
  WHEN {col} <  CURRENT_DATE + INTERVAL '3 months'                  THEN '1-3 Months'
  WHEN {col} <  CURRENT_DATE + INTERVAL '12 months'                 THEN '3-12 Months'
  WHEN {col} <  CURRENT_DATE + INTERVAL '24 months'                 THEN '1+ Years'
  ELSE '2+ Years'
END
"""


def fetch(cur, sql, params=None):
    cur.execute(sql, params or ())
    return cur.fetchall()


def matrix_query(supp_type, geo_filter):
    eos_col = "os_eos" if supp_type == "OS" else "hw_eos"
    return f"""
        WITH normalized AS (
          {ASSETS_NORMALIZED_CTE}
        ),
        bucketed AS (
          SELECT
            asset_class,
            {BUCKET_CASE.format(col=eos_col)} AS bucket
          FROM normalized
          WHERE asset_class IS NOT NULL
            AND {geo_filter}
        )
        SELECT asset_class, bucket, COUNT(*) AS n
        FROM bucketed
        GROUP BY asset_class, bucket
    """


def render_matrix(rows, class_order, label, geo_label):
    grid = {(r["asset_class"], r["bucket"]): r["n"] for r in rows}
    print(f"\n  {label}  [{geo_label}]")
    cols = ["Out of Support", "1-3 Months", "3-12 Months", "1+ Years", "2+ Years", "Total"]
    head = "  " + " ".join([f"{c:>15}" for c in [""] + cols])
    # asset-class column 32 wide, then 6 number columns
    print(f"  {'Asset Class':<32} " + " ".join([f"{c:>14}" for c in cols]))
    print(f"  {'-'*32} " + " ".join(["-"*14 for _ in cols]))
    totals = {c: 0 for c in cols}
    for cls in class_order:
        row_vals = []
        rowtotal = 0
        for b in BUCKETS:
            n = grid.get((cls, b), 0)
            row_vals.append(n)
            rowtotal += n
            totals[b] += n
        row_vals.append(rowtotal)
        totals["Total"] += rowtotal
        cells = " ".join([f"{v:>14,}" if v else f"{'0':>14}" for v in row_vals])
        print(f"  {cls:<32} {cells}")
    # totals row
    tot_cells = " ".join([f"{totals[b]:>14,}" if totals[b] else f"{'0':>14}" for b in cols])
    print(f"  {'-'*32} " + " ".join(["-"*14 for _ in cols]))
    print(f"  {'TOTAL':<32} {tot_cells}")


def main():
    print("Connecting (read-only)...")
    conn = psycopg2.connect(**CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    for geo_label, geo_filter in GEO_FILTERS.items():
        print()
        print("=" * 116)
        print(f"  LOCATION: {geo_label}")
        print("=" * 116)

        os_rows = fetch(cur, matrix_query("OS", geo_filter))
        render_matrix(os_rows, OS_CLASS_ORDER, "Supportability Matrix · OS", geo_label)

        hw_rows = fetch(cur, matrix_query("HW", geo_filter))
        render_matrix(hw_rows, HW_CLASS_ORDER, "Infrastructure Supportability · Hardware", geo_label)

    cur.close()
    conn.close()
    print("\nDone. Read-only.")


if __name__ == "__main__":
    main()
