import os
"""Per-group breakdown of SentinelOne validation buckets:
   Windows Workstations · macOS Workstations · Windows Servers · Linux Servers.
Same logic as sentinelone_validation.py but split per group on CSV side AND
DB side (via Q9 / per_sub_scope query)."""
import sys, re
from pathlib import Path
import psycopg2, pandas as pd
from dotenv import load_dotenv
load_dotenv()

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

S1_CSV = Path("c:/Users/RLE2016/Desktop/Automation/20May_Sentinels_Full_Report_20260520_034836_UTC(in).csv")
WS_CSV = Path("c:/Users/RLE2016/Desktop/Automation/cmdb_ci_computer (1).csv")
SV_CSV = Path("c:/Users/RLE2016/Desktop/Automation/cmdb_ci_server.csv")
DB_CFG = dict(host=os.getenv("DB_HOST", ""), port=5432,
              dbname=os.getenv("DB_NAME", "data-ingestion"), user=os.getenv("DB_USER", ""), password=os.getenv("DB_PASSWORD", ""),
              sslmode="require", connect_timeout=15)


def read(p):
    for enc in ["utf-8", "cp1252", "latin1"]:
        try: return pd.read_csv(p, low_memory=False, encoding=enc)
        except UnicodeDecodeError: continue


def parse_ver(v):
    if not isinstance(v, str) or not v.strip(): return (-1,-1,-1,-1)
    parts = re.split(r"[.\-+]", v.strip()); out = []
    for p in parts[:4]:
        try: out.append(int(p))
        except: out.append(-1)
    while len(out) < 4: out.append(-1)
    return tuple(out)


def main():
    s1 = read(S1_CSV)
    ws = read(WS_CSV)
    sv = read(SV_CSV)

    s1["_endpoint"] = s1["Endpoint Name"].fillna("").astype(str).str.strip().str.lower()
    s1["_devtype"]  = s1["Device Type"].fillna("").astype(str).str.strip().str.lower()
    s1["_os"]       = s1["OS"].fillna("").astype(str).str.strip().str.lower()
    s1["_opstate"]  = s1["Operational State"].fillna("").astype(str).str.strip().str.lower()
    ws["_name"]     = ws["name"].fillna("").astype(str).str.strip().str.lower()
    ws["_os"]       = ws["os"].fillna("").astype(str).str.strip().str.lower()
    sv["_name"]     = sv["name"].fillna("").astype(str).str.strip().str.lower()
    sv["_os"]       = sv["os"].fillna("").astype(str).str.strip().str.lower()

    def grp(dt, os):
        if dt in ("desktop","laptop") and os.startswith("windows"): return "Windows Workstations"
        if dt in ("desktop","laptop") and os == "macos":             return "macOS Workstations"
        if dt == "server" and os.startswith("windows"):              return "Windows Servers"
        if dt == "server" and os == "linux":                         return "Linux Servers"
        return None
    s1["_group"] = s1.apply(lambda r: grp(r["_devtype"], r["_os"]), axis=1)
    s1_scope = s1[s1["_group"].notna()].copy()

    ws_clean = ws[(ws["_name"] != "") & ~ws["_name"].str.startswith(("hrk-","krk-","nsok-"))]
    cmdb_sets = {
        "Windows Workstations": set(ws_clean[ws_clean["_os"].str.contains("windows", na=False)]["_name"].drop_duplicates()),
        "macOS Workstations":   set(ws_clean[ws_clean["_os"].str.contains("mac",     na=False)]["_name"].drop_duplicates()),
        "Windows Servers":      set(sv[sv["_os"].str.contains("windows", na=False)]["_name"].drop_duplicates()),
        "Linux Servers":        set(sv[sv["_os"].str.contains("linux",   na=False)]["_name"].drop_duplicates()),
    }
    s1_by_group = {g: set(s1_scope[s1_scope["_group"] == g]["_endpoint"].drop_duplicates()) for g in cmdb_sets}

    # Linux IP-match
    ip_re = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
    s1_lin = s1_scope[s1_scope["_group"] == "Linux Servers"]
    s1_lin_ips = set(); s1_host_ips = {}
    for _, r in s1_lin.iterrows():
        ips = set(ip_re.findall(str(r.get("IP Addresses") or "")))
        if ips:
            s1_lin_ips |= ips
            s1_host_ips[r["_endpoint"]] = ips
    cmdb_lin = sv[sv["_os"].str.contains("linux", na=False)][["_name","ip_address"]].copy()
    cmdb_lin["ip_address"] = cmdb_lin["ip_address"].fillna("").astype(str).str.strip()
    cmdb_lin = cmdb_lin[cmdb_lin["ip_address"] != ""]
    cmdb_lin_ip_map = dict(zip(cmdb_lin["_name"], cmdb_lin["ip_address"]))
    cmdb_lin_ip_set = set(cmdb_lin_ip_map.values())
    ip_covered  = {h for h, ip in cmdb_lin_ip_map.items() if ip in s1_lin_ips}
    s1_ip_match = {h for h, ips in s1_host_ips.items() if ips & cmdb_lin_ip_set}

    top_versions = {}
    for g in cmdb_sets:
        vers = s1_scope[s1_scope["_group"] == g]["Agent Version"].dropna().unique().tolist()
        top_versions[g] = sorted(vers, key=parse_ver, reverse=True)[0] if vers else None

    # Per-group buckets
    GROUPS = ["Windows Workstations","macOS Workstations","Windows Servers","Linux Servers"]
    BUCKETS = ["compliant","ver_outdated","not_installed","inactive","installed_via_ip","no_cmdb_match","decommissioned"]
    per_group = {g: {b: 0 for b in BUCKETS} for g in GROUPS}
    per_group_cmdb_total = {g: len(cmdb_sets[g]) for g in GROUPS}
    per_group_s1_total   = {g: len(s1_by_group[g]) for g in GROUPS}

    for g in GROUPS:
        cm = cmdb_sets[g]; s1n = s1_by_group[g]
        both = cm & s1n; only_c = cm - s1n; only_s = s1n - cm
        # not_installed / installed_via_ip
        if g == "Linux Servers":
            for h in only_c:
                if h in ip_covered: per_group[g]["installed_via_ip"] += 1
                else:               per_group[g]["not_installed"]     += 1
        else:
            per_group[g]["not_installed"] += len(only_c)
        # in-both: compliant / outdated / inactive
        sub = s1_scope[(s1_scope["_group"] == g) & (s1_scope["_endpoint"].isin(both))]
        for _, r in sub.iterrows():
            is_na = r["_opstate"] in ("not disabled","na")
            if is_na and r["Agent Version"] == top_versions[g]: per_group[g]["compliant"] += 1
            elif is_na: per_group[g]["ver_outdated"] += 1
            else:       per_group[g]["inactive"] += 1
        # S1-only: s1_ip_matched / no_cmdb_match / decommissioned
        sub2 = s1_scope[(s1_scope["_group"] == g) & (s1_scope["_endpoint"].isin(only_s))]
        for _, r in sub2.iterrows():
            is_na = r["_opstate"] in ("not disabled","na")
            host = r["_endpoint"]
            if g == "Linux Servers" and host in s1_ip_match:
                pass  # IP-matched S1 agents — not counted in no_cmdb_match (per SQL)
            elif is_na: per_group[g]["no_cmdb_match"] += 1
            else:       per_group[g]["decommissioned"] += 1

    # ----- print -----
    print()
    print("S1 in scope / CMDB universe per group:")
    print(f"  {'group':<22} {'CMDB':>8} {'S1':>8}")
    print("  " + "-"*42)
    for g in GROUPS:
        print(f"  {g:<22} {per_group_cmdb_total[g]:>8,} {per_group_s1_total[g]:>8,}")

    print()
    print(f"  {'group':<22} {'compl':>6} {'outdate':>8} {'notinst':>8} {'inactive':>9} {'via_ip':>7} {'no_cmdb':>8} {'decomm':>7} {'TOTAL':>7}")
    print("  " + "-"*84)
    totals = {b: 0 for b in BUCKETS}
    for g in GROUPS:
        row = per_group[g]; rowtotal = sum(row.values())
        print(f"  {g:<22} {row['compliant']:>6,} {row['ver_outdated']:>8,} {row['not_installed']:>8,} {row['inactive']:>9,} {row['installed_via_ip']:>7,} {row['no_cmdb_match']:>8,} {row['decommissioned']:>7,} {rowtotal:>7,}")
        for b in BUCKETS: totals[b] += row[b]
    print("  " + "-"*84)
    print(f"  {'TOTAL':<22} {totals['compliant']:>6,} {totals['ver_outdated']:>8,} {totals['not_installed']:>8,} {totals['inactive']:>9,} {totals['installed_via_ip']:>7,} {totals['no_cmdb_match']:>8,} {totals['decommissioned']:>7,} {sum(totals.values()):>7,}")

    # ---- Query DB for per-group as well (using same final-reproducer pattern) ----
    sql_text = Path("c:/Users/RLE2016/Desktop/Automation/sentinelone_sql_queries.txt").read_text(encoding="utf-8")
    idx = sql_text.rfind("\nWITH")
    final_sql = sql_text[idx:].rstrip()
    if not final_sql.endswith(";"): final_sql += ";"
    # we want a per-group cut of the same combined logic
    final_with_group = final_sql.replace(
        "bucket_totals AS (",
        "bucket_totals_by_group AS (SELECT group_label AS g, "
        "COUNT(*) FILTER (WHERE compliance_status='compliant')::INT AS compliant, "
        "COUNT(*) FILTER (WHERE compliance_status='version_outdated')::INT AS outdated, "
        "COUNT(*) FILTER (WHERE compliance_status='not_installed')::INT AS not_installed, "
        "COUNT(*) FILTER (WHERE compliance_status='inactive')::INT AS inactive, "
        "COUNT(*) FILTER (WHERE compliance_status='installed_via_ip')::INT AS installed_via_ip "
        "FROM cmdb_side_deduped GROUP BY group_label), s1only_by_group AS (SELECT group_label AS g, "
        "COUNT(*) FILTER (WHERE compliance_status='no_cmdb_match')::INT AS no_cmdb_match, "
        "COUNT(*) FILTER (WHERE compliance_status='decommissioned')::INT AS decommissioned "
        "FROM detail_with_scope WHERE compliance_status IN ('no_cmdb_match','decommissioned') GROUP BY group_label), bucket_totals AS ("
    )
    # but we need detail_with_scope's group_label so the join works. Let's use a simpler approach
    # — just query the per-group breakdown directly from a CTE.

    simpler_per_group_sql = """
WITH s1_dedup AS (
  SELECT DISTINCT ON (s1_agent_id) group_label, host_lower, s1_agent_id, computer_name,
         operational_state, agent_version, last_active_date, ipv4_addresses
  FROM (
    SELECT CASE
      WHEN machine_type IN ('desktop','laptop') AND LOWER(os_type)='windows' THEN 'Windows Workstations'
      WHEN machine_type IN ('desktop','laptop') AND LOWER(os_type)='macos'   THEN 'macOS Workstations'
      WHEN machine_type = 'server'              AND LOWER(os_type)='windows' THEN 'Windows Servers'
      WHEN machine_type = 'server'              AND LOWER(os_type)='linux'   THEN 'Linux Servers'
    END AS group_label, LOWER(computer_name) AS host_lower,
    s1_agent_id, computer_name, operational_state, agent_version, last_active_date, ipv4_addresses
    FROM public.s1_coverage_snapshot WHERE deleted_at IS NULL AND computer_name IS NOT NULL) t
  WHERE group_label IS NOT NULL ORDER BY s1_agent_id, last_active_date DESC NULLS LAST
),
version_ranks AS (
  SELECT group_label, agent_version,
         DENSE_RANK() OVER (PARTITION BY group_label ORDER BY string_to_array(agent_version,'.')::int[] DESC) - 1 AS ver_rank
  FROM (SELECT DISTINCT group_label, agent_version FROM s1_dedup WHERE agent_version IS NOT NULL
        UNION SELECT 'Windows Workstations','25.2.6.442' UNION SELECT 'Windows Servers','25.2.6.442'
        UNION SELECT 'macOS Workstations','25.4.2.8594' UNION SELECT 'Linux Servers','25.4.2.21') v
),
cmdb_set AS (
  SELECT DISTINCT 'Windows Workstations'::TEXT AS group_label, LOWER(computer_name) AS host_lower FROM public.cmdb_workstations_new
   WHERE deleted_at IS NULL AND os_type ILIKE '%windows%' AND computer_name IS NOT NULL
     AND (short_description IS NULL OR LOWER(short_description) NOT LIKE '%appliance%')
     AND (hosted_at IS NULL OR LOWER(hosted_at) NOT LIKE '%syntax%')
  UNION SELECT DISTINCT 'macOS Workstations', LOWER(computer_name) FROM public.cmdb_workstations_new
   WHERE deleted_at IS NULL AND os_type ILIKE '%mac%' AND computer_name IS NOT NULL
     AND (short_description IS NULL OR LOWER(short_description) NOT LIKE '%appliance%')
     AND (hosted_at IS NULL OR LOWER(hosted_at) NOT LIKE '%syntax%')
  UNION SELECT DISTINCT 'Windows Servers', LOWER(name) FROM public.cmdb_servers
   WHERE deleted_at IS NULL AND type='Windows Server' AND install_status IN ('Installed','Stopped') AND name IS NOT NULL
     AND (short_description IS NULL OR LOWER(short_description) NOT LIKE '%appliance%')
     AND (hosted_at IS NULL OR LOWER(hosted_at) NOT LIKE '%syntax%')
  UNION SELECT DISTINCT 'Linux Servers', LOWER(name) FROM public.cmdb_servers
   WHERE deleted_at IS NULL AND type='Linux Server' AND install_status IN ('Installed','Stopped') AND name IS NOT NULL
     AND (short_description IS NULL OR LOWER(short_description) NOT LIKE '%appliance%')
     AND (hosted_at IS NULL OR LOWER(hosted_at) NOT LIKE '%syntax%')
),
s1_linux_ips AS (SELECT DISTINCT host_lower, TRIM(ip) AS ip FROM s1_dedup s, LATERAL unnest(string_to_array(s.ipv4_addresses, ',')) AS ip
   WHERE s.group_label='Linux Servers' AND s.ipv4_addresses IS NOT NULL AND s.ipv4_addresses != ''),
cmdb_linux AS (SELECT DISTINCT LOWER(name) AS host_lower, TRIM(ip_address) AS ip FROM public.cmdb_servers
   WHERE deleted_at IS NULL AND type='Linux Server' AND install_status IN ('Installed','Stopped')
     AND name IS NOT NULL AND ip_address IS NOT NULL AND TRIM(ip_address) != ''
     AND (short_description IS NULL OR LOWER(short_description) NOT LIKE '%appliance%')
     AND (hosted_at IS NULL OR LOWER(hosted_at) NOT LIKE '%syntax%')),
linux_ip_covered AS (SELECT DISTINCT cl.host_lower AS cmdb_host_lower FROM cmdb_linux cl JOIN s1_linux_ips sip ON cl.ip = sip.ip),
linux_s1_cmdb_matched AS (SELECT DISTINCT s.host_lower FROM s1_linux_ips s JOIN cmdb_linux cl ON cl.ip = s.ip),
combined AS (SELECT COALESCE(s.group_label, c.group_label) AS group_label,
    COALESCE(s.host_lower, c.host_lower) AS host_lower,
    s.operational_state, s.agent_version, vr.ver_rank,
    (s.host_lower IS NOT NULL) AS in_s1, (c.host_lower IS NOT NULL) AS in_cmdb,
    (li.cmdb_host_lower IS NOT NULL) AS ip_covered, (li2.host_lower IS NOT NULL) AS s1_ip_matched
  FROM s1_dedup s FULL OUTER JOIN cmdb_set c ON s.group_label=c.group_label AND s.host_lower=c.host_lower
  LEFT JOIN version_ranks vr ON vr.group_label=s.group_label AND vr.agent_version=s.agent_version
  LEFT JOIN linux_ip_covered li ON COALESCE(s.group_label,c.group_label)='Linux Servers' AND li.cmdb_host_lower=COALESCE(s.host_lower,c.host_lower)
  LEFT JOIN linux_s1_cmdb_matched li2 ON s.group_label='Linux Servers' AND li2.host_lower=s.host_lower),
detail AS (SELECT group_label, host_lower, operational_state, ver_rank,
    CASE WHEN NOT in_s1 AND in_cmdb AND ip_covered THEN 'installed_via_ip'
         WHEN NOT in_s1 AND in_cmdb THEN 'not_installed'
         WHEN in_s1 AND in_cmdb  AND LOWER(operational_state)='na' AND ver_rank<=1 THEN 'compliant'
         WHEN in_s1 AND in_cmdb  AND LOWER(operational_state)='na' THEN 'version_outdated'
         WHEN in_s1 AND in_cmdb  AND LOWER(operational_state)<>'na' THEN 'inactive'
         WHEN in_s1 AND NOT in_cmdb AND s1_ip_matched THEN 's1_ip_matched'
         WHEN in_s1 AND NOT in_cmdb AND LOWER(operational_state)='na' THEN 'no_cmdb_match'
         WHEN in_s1 AND NOT in_cmdb AND LOWER(operational_state)<>'na' THEN 'decommissioned'
    END AS compliance_status FROM combined),
cmdb_dedup AS (SELECT DISTINCT ON (group_label, host_lower) group_label, host_lower, compliance_status
  FROM detail WHERE compliance_status NOT IN ('no_cmdb_match','decommissioned','s1_ip_matched')
  ORDER BY group_label, host_lower, compliance_status)
SELECT group_label,
  COUNT(*) FILTER (WHERE compliance_status='compliant')::INT AS compliant,
  COUNT(*) FILTER (WHERE compliance_status='version_outdated')::INT AS ver_outdated,
  COUNT(*) FILTER (WHERE compliance_status='not_installed')::INT AS not_installed,
  COUNT(*) FILTER (WHERE compliance_status='inactive')::INT AS inactive,
  COUNT(*) FILTER (WHERE compliance_status='installed_via_ip')::INT AS installed_via_ip,
  (SELECT COUNT(*) FILTER (WHERE group_label=cd.group_label AND compliance_status='no_cmdb_match') FROM detail) AS no_cmdb_match,
  (SELECT COUNT(*) FILTER (WHERE group_label=cd.group_label AND compliance_status='decommissioned') FROM detail) AS decommissioned
FROM cmdb_dedup cd
GROUP BY group_label
ORDER BY 1;
"""
    conn = psycopg2.connect(**DB_CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor()
    cur.execute(simpler_per_group_sql)
    cols = [d[0] for d in cur.description]
    db_per_group = {row[0]: dict(zip(cols[1:], row[1:])) for row in cur.fetchall()}
    cur.close(); conn.close()

    print()
    print("DB SIDE — same breakdown per group:")
    print(f"  {'group':<22} {'compl':>6} {'outdate':>8} {'notinst':>8} {'inactive':>9} {'via_ip':>7} {'no_cmdb':>8} {'decomm':>7} {'TOTAL':>7}")
    print("  " + "-"*84)
    db_totals = {b: 0 for b in BUCKETS}
    for g in GROUPS:
        row = db_per_group.get(g, {})
        c = row.get("compliant",0) or 0; o = row.get("ver_outdated",0) or 0
        ni = row.get("not_installed",0) or 0; ia = row.get("inactive",0) or 0
        vi = row.get("installed_via_ip",0) or 0
        nc = row.get("no_cmdb_match",0) or 0; dc = row.get("decommissioned",0) or 0
        rt = c+o+ni+ia+vi+nc+dc
        print(f"  {g:<22} {c:>6,} {o:>8,} {ni:>8,} {ia:>9,} {vi:>7,} {nc:>8,} {dc:>7,} {rt:>7,}")
        db_totals["compliant"]        += c
        db_totals["ver_outdated"]     += o
        db_totals["not_installed"]    += ni
        db_totals["inactive"]         += ia
        db_totals["installed_via_ip"] += vi
        db_totals["no_cmdb_match"]    += nc
        db_totals["decommissioned"]   += dc
    print("  " + "-"*84)
    print(f"  {'TOTAL':<22} {db_totals['compliant']:>6,} {db_totals['ver_outdated']:>8,} {db_totals['not_installed']:>8,} {db_totals['inactive']:>9,} {db_totals['installed_via_ip']:>7,} {db_totals['no_cmdb_match']:>8,} {db_totals['decommissioned']:>7,} {sum(db_totals.values()):>7,}")


if __name__ == "__main__":
    main()
