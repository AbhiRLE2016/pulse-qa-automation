import os
"""
SentinelOne validation: DB final-reproducer vs CSV-only reconstruction.

Three data sources:
  - S1 CSV   (20May_Sentinels_Full_Report_20260520_034836_UTC(in).csv)  — agent inventory
  - CMDB workstations CSV (cmdb_ci_computer (1).csv)
  - CMDB servers CSV      (cmdb_ci_server.csv)

Plus:
  - DB s1_coverage_snapshot + cmdb_workstations_new + cmdb_servers
  - The FINAL REPRODUCER from sentinelone_sql_queries.txt

Output: HTML + CSV reports.
"""
import sys, csv, re
from pathlib import Path
from datetime import datetime
import psycopg2, pandas as pd
from dotenv import load_dotenv
load_dotenv()

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

S1_CSV    = Path("c:/Users/RLE2016/Desktop/Automation/20May_Sentinels_Full_Report_20260520_034836_UTC(in).csv")
WS_CSV    = Path("c:/Users/RLE2016/Desktop/Automation/cmdb_ci_computer (1).csv")
SV_CSV    = Path("c:/Users/RLE2016/Desktop/Automation/cmdb_ci_server.csv")
SQL_FILE  = Path("c:/Users/RLE2016/Desktop/Automation/sentinelone_sql_queries.txt")
OUT_DIR   = Path("c:/Users/RLE2016/Desktop/Automation/Automation_Prototype/tools/reports")
OUT_DIR.mkdir(parents=True, exist_ok=True)

DB_CFG = dict(
    host=os.getenv("DB_HOST", ""),
    port=5432, dbname=os.getenv("DB_NAME", "data-ingestion"), user=os.getenv("DB_USER", ""), password=os.getenv("DB_PASSWORD", ""),
    sslmode="require", connect_timeout=15,
)


def read_csv_auto(path):
    for enc in ["utf-8", "cp1252", "latin1"]:
        try:
            return pd.read_csv(path, low_memory=False, encoding=enc)
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"could not decode {path}")


def parse_version_tuple(v):
    if not isinstance(v, str) or not v.strip(): return (-1,-1,-1,-1)
    parts = re.split(r"[.\-+]", v.strip())
    out = []
    for p in parts[:4]:
        try: out.append(int(p))
        except: out.append(-1)
    while len(out) < 4: out.append(-1)
    return tuple(out)


def main():
    # --------------- 1) Load all four sources ---------------
    print("Loading CSVs...")
    s1   = read_csv_auto(S1_CSV)
    ws   = read_csv_auto(WS_CSV)
    sv   = read_csv_auto(SV_CSV)
    print(f"  S1 CSV: {len(s1):,} rows")
    print(f"  CMDB workstations CSV: {len(ws):,} rows")
    print(f"  CMDB servers CSV:      {len(sv):,} rows")

    # Normalize
    s1["_endpoint"] = s1["Endpoint Name"].fillna("").astype(str).str.strip().str.lower()
    s1["_devtype"]  = s1["Device Type"].fillna("").astype(str).str.strip().str.lower()
    s1["_os"]       = s1["OS"].fillna("").astype(str).str.strip().str.lower()
    s1["_opstate"]  = s1["Operational State"].fillna("").astype(str).str.strip().str.lower()

    ws["_name"]     = ws["name"].fillna("").astype(str).str.strip().str.lower()
    ws["_os"]       = ws["os"].fillna("").astype(str).str.strip().str.lower()
    sv["_name"]     = sv["name"].fillna("").astype(str).str.strip().str.lower()
    sv["_os"]       = sv["os"].fillna("").astype(str).str.strip().str.lower()
    sv["_type"]     = sv["sys_class_name"].fillna("").astype(str).str.strip().str.lower()

    # Map S1 device_type + OS into the dashboard's group_label
    def group_label(devtype, os):
        if devtype in ("desktop","laptop") and os.startswith("windows"):
            return "Windows Workstations"
        if devtype in ("desktop","laptop") and os == "macos":
            return "macOS Workstations"
        if devtype == "server" and os.startswith("windows"):
            return "Windows Servers"
        if devtype == "server" and os == "linux":
            return "Linux Servers"
        return None
    s1["_group"] = s1.apply(lambda r: group_label(r["_devtype"], r["_os"]), axis=1)
    s1_in_scope = s1[s1["_group"].notna()].copy()
    print(f"  S1 in dashboard scope: {len(s1_in_scope):,}")
    print()

    # CMDB sets per group
    ws_clean = ws[(ws["_name"] != "") & ~ws["_name"].str.startswith(("hrk-","krk-","nsok-"))]
    cmdb_win = set(ws_clean[ws_clean["_os"].str.contains("windows", na=False)]["_name"].drop_duplicates())
    cmdb_mac = set(ws_clean[ws_clean["_os"].str.contains("mac", na=False)]["_name"].drop_duplicates())
    sv_clean = sv[sv["_name"] != ""]
    cmdb_winsrv = set(sv_clean[sv_clean["_os"].str.contains("windows", na=False)]["_name"].drop_duplicates())
    cmdb_linsrv = set(sv_clean[sv_clean["_os"].str.contains("linux", na=False)]["_name"].drop_duplicates())

    print(f"  CMDB Windows Workstations: {len(cmdb_win):,}")
    print(f"  CMDB macOS   Workstations: {len(cmdb_mac):,}")
    print(f"  CMDB Windows Servers:      {len(cmdb_winsrv):,}")
    print(f"  CMDB Linux   Servers:      {len(cmdb_linsrv):,}")
    print(f"  TOTAL CMDB universe (S1 scope): {len(cmdb_win)+len(cmdb_mac)+len(cmdb_winsrv)+len(cmdb_linsrv):,}")

    # --------------- 2) CSV-only join: replicate the dashboard buckets ---------------
    print()
    print("=" * 90)
    print(" SECTION A — CSV-only reconstruction of dashboard buckets")
    print("=" * 90)

    cmdb_sets = {
        "Windows Workstations": cmdb_win,
        "macOS Workstations":   cmdb_mac,
        "Windows Servers":      cmdb_winsrv,
        "Linux Servers":        cmdb_linsrv,
    }

    s1_endpoints_by_group = {
        g: set(s1_in_scope[s1_in_scope["_group"] == g]["_endpoint"].drop_duplicates())
        for g in cmdb_sets
    }

    buckets = {"compliant": 0, "version_outdated": 0, "not_installed": 0,
               "inactive": 0, "installed_via_ip": 0, "s1_ip_matched": 0,
               "no_cmdb_match": 0, "decommissioned": 0,
               "active_s1_agents": 0, "total_cmdb": 0}

    # ---------- IP-match logic for Linux servers (rule from SQL lines 232-258) ----------
    # 1. Build s1_linux_ips: every IP listed by any Linux Server S1 agent
    # 2. Build cmdb_linux_ips: hostname -> ip from cmdb_ci_server (Linux only, install_status in Installed/Stopped)
    # 3. linux_ip_covered = CMDB Linux servers whose IP appears in s1_linux_ips → mark installed_via_ip
    # 4. linux_s1_cmdb_matched = S1 Linux agent hostnames whose IPs match a CMDB Linux server → mark s1_ip_matched

    s1_lin = s1_in_scope[s1_in_scope["_group"] == "Linux Servers"].copy()
    s1_linux_ips_set = set()
    s1_hostname_ips = {}    # hostname -> set of ipv4s

    # IP Addresses column is stored as a Python-list string repr:
    # "['10.81.11.198', 'fe80::df:42ff:fe0e:99e1']"
    # Extract IPv4 addresses only (skip IPv6 like fe80::).
    ip_re = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
    for _, r in s1_lin.iterrows():
        host = r["_endpoint"]
        ip_field = str(r.get("IP Addresses") or "")
        if ip_field and ip_field != "nan":
            ips = set(ip_re.findall(ip_field))
            if ips:
                s1_linux_ips_set |= ips
                s1_hostname_ips[host] = ips

    # cmdb linux: name + ip_address
    cmdb_lin_df = sv_clean[sv_clean["_os"].str.contains("linux", na=False)][["_name","ip_address"]].copy()
    cmdb_lin_df["ip_address"] = cmdb_lin_df["ip_address"].fillna("").astype(str).str.strip()
    cmdb_lin_df = cmdb_lin_df[cmdb_lin_df["ip_address"] != ""]
    cmdb_linux_ip_map  = {}   # hostname -> ip
    cmdb_linux_ip_set  = set()
    for _, r in cmdb_lin_df.iterrows():
        cmdb_linux_ip_map[r["_name"]] = r["ip_address"]
        cmdb_linux_ip_set.add(r["ip_address"])

    # linux_ip_covered: CMDB linux hostnames whose IP appears in S1 linux IPs
    linux_ip_covered = {host for host, ip in cmdb_linux_ip_map.items() if ip in s1_linux_ips_set}
    # linux_s1_cmdb_matched: S1 linux hostnames whose IP appears in CMDB linux IPs
    linux_s1_cmdb_matched = {host for host, ips in s1_hostname_ips.items() if ips & cmdb_linux_ip_set}

    print(f"  Linux IP-match: CMDB linux with IP in S1: {len(linux_ip_covered):,}")
    print(f"  Linux IP-match: S1 linux with IP in CMDB: {len(linux_s1_cmdb_matched):,}")

    # Version ranks per group (top-1 rank == compliant, anything else == outdated)
    def top1(group_endpoints):
        group_df = s1_in_scope[s1_in_scope["_group"] == group_endpoints]
        versions = group_df[group_df["Agent Version"].notna()]["Agent Version"].unique().tolist()
        ranked = sorted(versions, key=parse_version_tuple, reverse=True)
        return ranked[0] if ranked else None

    top_versions = {g: top1(g) for g in cmdb_sets}
    print(f"  Top version per group: {top_versions}")

    for g, cmdb_names in cmdb_sets.items():
        s1_names = s1_endpoints_by_group[g]
        both = cmdb_names & s1_names
        only_cmdb = cmdb_names - s1_names  # not installed (or installed_via_ip for Linux)
        only_s1   = s1_names - cmdb_names  # no_cmdb_match (or decomm) (or s1_ip_matched for Linux)
        buckets["total_cmdb"] += len(cmdb_names)

        # CMDB-only rows: split into installed_via_ip vs not_installed (Linux only)
        if g == "Linux Servers":
            for host in only_cmdb:
                if host in linux_ip_covered:
                    buckets["installed_via_ip"] += 1
                else:
                    buckets["not_installed"] += 1
        else:
            buckets["not_installed"] += len(only_cmdb)

        # For "both" rows, classify by operational state + version
        for name in both:
            row = s1_in_scope[(s1_in_scope["_group"] == g) & (s1_in_scope["_endpoint"] == name)].iloc[0]
            op = row["_opstate"]
            ver = row["Agent Version"]
            is_na = (op == "not disabled" or op == "na")
            if is_na and ver == top_versions[g]:
                buckets["compliant"] += 1
            elif is_na:
                buckets["version_outdated"] += 1
            else:
                buckets["inactive"] += 1

        # S1-only rows: split into s1_ip_matched (Linux, IP found in CMDB), no_cmdb_match, decommissioned
        for name in only_s1:
            row = s1_in_scope[(s1_in_scope["_group"] == g) & (s1_in_scope["_endpoint"] == name)].iloc[0]
            op = row["_opstate"]
            is_na = (op == "not disabled" or op == "na")
            if g == "Linux Servers" and name in linux_s1_cmdb_matched:
                buckets["s1_ip_matched"] += 1
            elif is_na:
                buckets["no_cmdb_match"] += 1
            else:
                buckets["decommissioned"] += 1

    # active_s1_agents = compliant + outdated + inactive (per SQL final reproducer line 467)
    buckets["active_s1_agents"] = buckets["compliant"] + buckets["version_outdated"] + buckets["inactive"]
    # total_cmdb in DB = compliant + outdated + not_installed + inactive + installed_via_ip
    buckets["total_cmdb"] = (buckets["compliant"] + buckets["version_outdated"] +
                              buckets["not_installed"] + buckets["inactive"] + buckets["installed_via_ip"])
    coverage_pct_csv = round(((buckets["total_cmdb"] - buckets["not_installed"]) /
                              buckets["total_cmdb"] * 1000)) / 10 if buckets["total_cmdb"] else 0
    buckets["coverage_pct"] = coverage_pct_csv

    print()
    print(f"  CSV-derived dashboard buckets:")
    for k in ["coverage_pct","total_cmdb","active_s1_agents","compliant","version_outdated",
              "not_installed","inactive","no_cmdb_match","decommissioned"]:
        print(f"     {k:<22} {buckets[k]:,}" if isinstance(buckets[k],(int,float)) else f"     {k:<22} {buckets[k]}")

    # --------------- 3) DB side: run the final reproducer ---------------
    print()
    print("=" * 90)
    print(" SECTION B — DB final reproducer (from sentinelone_sql_queries.txt)")
    print("=" * 90)
    sql_text = SQL_FILE.read_text(encoding="utf-8")
    # The FINAL REPRODUCER WITH/SELECT block starts AFTER the last "expected output" comment
    # which contains "no_cmdb_match=501" — pick everything after the last "===" before "WITH"
    # Simpler: find the last occurrence of "\nWITH" before the final ";"
    idx = sql_text.rfind("\nWITH")
    if idx == -1:
        raise RuntimeError("could not find final WITH block in sentinelone_sql_queries.txt")
    final_sql = sql_text[idx:].rstrip()
    if not final_sql.endswith(";"):
        final_sql += ";"

    conn = psycopg2.connect(**DB_CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor()
    cur.execute(final_sql)
    cols = [d[0] for d in cur.description]
    db_row = dict(zip(cols, cur.fetchone()))

    # Also pull raw S1 DB row count for the row-level sanity check
    cur.execute("SELECT COUNT(*) FROM public.s1_coverage_snapshot WHERE deleted_at IS NULL")
    db_total_active = cur.fetchone()[0]
    cur.execute("""SELECT COUNT(*) FROM public.s1_coverage_snapshot
                   WHERE deleted_at IS NULL AND machine_type IN ('desktop','laptop','server')""")
    db_total_inscope = cur.fetchone()[0]
    cur.close(); conn.close()

    print(f"  DB s1_coverage_snapshot active: {db_total_active:,}")
    print(f"  DB in-scope (machine_type IN desktop/laptop/server): {db_total_inscope:,}")
    print()
    print(f"  DB dashboard tiles (final reproducer):")
    for k, v in db_row.items():
        print(f"     {k:<22} {v}")

    # --------------- 4) Comparison table ---------------
    print()
    print("=" * 90)
    print(" RECONCILIATION  —  CSV-derived  vs  DB tiles")
    print("=" * 90)
    pairs = [
        ("S1 raw rows in scope", len(s1_in_scope), db_total_inscope),
        ("coverage_pct",         buckets["coverage_pct"],     float(db_row.get("coverage_pct") or 0)),
        ("CMDB workstations (universe)", buckets["total_cmdb"], db_row.get("cmdb_workstations")),
        ("Active S1 agents",     buckets["active_s1_agents"], db_row.get("active_s1_agents")),
        ("Compliant",            buckets["compliant"],        db_row.get("compliant")),
        ("Ver Outdated",         buckets["version_outdated"], db_row.get("ver_outdated")),
        ("Not Installed",        buckets["not_installed"],    db_row.get("not_installed")),
        ("Inactive",             buckets["inactive"],         db_row.get("inactive")),
        ("Installed via IP (Linux)", buckets["installed_via_ip"], db_row.get("installed_via_ip")),
        ("No CMDB Match",        buckets["no_cmdb_match"],    db_row.get("no_cmdb_match")),
        ("Decommissioned",       buckets["decommissioned"],   db_row.get("decommissioned")),
    ]
    print(f"  {'metric':<30} {'CSV calc':>12} {'DB tile':>12} {'Δ':>10}")
    print("  " + "-" * 70)
    for label, c, d in pairs:
        if isinstance(c,(int,float)) and isinstance(d,(int,float)):
            delta = float(c) - float(d)
            ds = f"{delta:+,g}" if isinstance(c, float) or isinstance(d, float) else f"{delta:+,.0f}"
        else:
            ds = ""
        cs = f"{c:,}" if isinstance(c,(int,float)) else str(c)
        dss = f"{d:,}" if isinstance(d,(int,float)) else str(d)
        print(f"  {label:<30} {cs:>12} {dss:>12} {ds:>10}")

    # --------------- 5) Save outputs ---------------
    date_tag = datetime.now().strftime("%d-%m-%Y")
    csv_out  = OUT_DIR / f"sentinelone_validation_{date_tag}.csv"
    html_out = OUT_DIR / f"sentinelone_validation_{date_tag}.html"

    with csv_out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["metric","csv_calc","db_tile","delta"])
        for label, c, d in pairs:
            delta = (float(c) - float(d)) if isinstance(c,(int,float)) and isinstance(d,(int,float)) else ""
            w.writerow([label, c, d, delta])

    today = datetime.now().strftime("%d %b %Y · %H:%M")
    body = ""
    for label, c, d in pairs:
        if isinstance(c,(int,float)) and isinstance(d,(int,float)):
            delta = float(c) - float(d)
            col = "#4ade80" if abs(delta) < 1 else "#fbbf24"
            ds = f"{delta:+,g}"
        else:
            col = "#9ca3af"; ds = ""
        cs = f"{c:,}" if isinstance(c,(int,float)) else str(c)
        dss = f"{d:,}" if isinstance(d,(int,float)) else str(d)
        body += (f"<tr><td>{label}</td><td style='text-align:right'>{cs}</td>"
                 f"<td style='text-align:right'>{dss}</td>"
                 f"<td style='text-align:right;color:{col}'>{ds}</td></tr>")

    html = f"""<!doctype html><html><head><meta charset='utf-8'><title>SentinelOne validation {today}</title>
<style>body{{background:#0b0d18;color:#e5e7eb;font-family:-apple-system,'Segoe UI',sans-serif;padding:32px;max-width:1100px;margin:0 auto}}
h1{{font-size:22px;margin-bottom:6px}}.meta{{color:#9ca3af;font-size:13px;margin-bottom:24px}}
table{{border-collapse:collapse;width:100%;background:#0f172a;border-radius:10px;overflow:hidden;margin-top:8px}}
th,td{{padding:10px 16px;border-bottom:1px solid #1f2937;font-size:13.5px}}
th{{background:#1f2937;color:#a5b4fc;text-align:left;font-weight:600;font-size:11px;letter-spacing:.08em;text-transform:uppercase}}
.summary{{background:linear-gradient(135deg,rgba(167,139,250,0.13),rgba(56,189,248,0.04));border:1px solid rgba(167,139,250,0.40);border-radius:14px;padding:18px 22px;margin-bottom:24px}}
.footer{{margin-top:24px;color:#6b7280;font-size:12px}}</style></head><body>
<h1>SentinelOne · DB Tiles vs CSV-Reconstructed Buckets</h1>
<div class='meta'>{today} &nbsp;·&nbsp; S1 CSV: <code>{S1_CSV.name}</code> ({len(s1):,} rows / {len(s1_in_scope):,} in dashboard scope)
 &nbsp;·&nbsp; CMDB workstations CSV: <code>{WS_CSV.name}</code> ({len(ws):,})
 &nbsp;·&nbsp; CMDB servers CSV: <code>{SV_CSV.name}</code> ({len(sv):,})</div>

<div class='summary'>
  <div style='font-size:11px;color:#a5b4fc;letter-spacing:.12em;text-transform:uppercase;font-weight:700;margin-bottom:6px'>Validation approach</div>
  <div style='font-size:13.5px;color:#e5e7eb;line-height:1.55'>
    Joined the S1 console export with both CMDB exports (workstations + servers) using the dashboard's same group_label / version-ranking rules. Then compared the resulting buckets against the DB's final reproducer query for the dashboard tiles. Each row shows CSV-side calculation vs DB-side, plus the Δ.
  </div>
</div>

<table><thead><tr><th>metric</th><th style='text-align:right'>CSV calculation</th><th style='text-align:right'>DB tile</th><th style='text-align:right'>Δ</th></tr></thead>
<tbody>{body}</tbody></table>

<div class='footer'>
Filters: S1 in scope = device_type ∈ {{desktop, laptop, server}} + OS ∈ {{windows, macos, linux}}.
CMDB workstations clean = exclude hostnames starting with hrk-/krk-/nsok- (kiosk).
A device is "Compliant" when in_s1 AND in_cmdb AND op_state='not disabled' AND agent_version == top-1 for its group.
</div>
</body></html>"""
    html_out.write_text(html, encoding="utf-8")
    print()
    print(f"  csv  → {csv_out}")
    print(f"  html → {html_out}")


if __name__ == "__main__":
    main()
