import os
"""
Cross-check the ServiceNow CMDB export against the Umbrella console export.

Reproduces the dashboard's CMDB-vs-Umbrella join purely from the two CSVs,
PLUS verifies against the DB ingest (cmdb_workstations_new + umbrella_coverage_snapshot).

Section A: SN CMDB CSV vs DB cmdb_workstations_new — did the ingest capture every row?
Section B: SN CMDB CSV vs Umbrella CSV — which devices are in CMDB but not in Umbrella, vice versa?
Section C: Compare these CSV-only numbers against the DB dashboard tiles.

Outputs CSV + HTML report.
"""
import sys, csv, re
from pathlib import Path
from datetime import datetime
import psycopg2, pandas as pd
from dotenv import load_dotenv
load_dotenv()

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CMDB_CSV = Path("c:/Users/RLE2016/Desktop/Automation/cmdb_ci_computer (1).csv")
UMB_CSV  = Path("c:/Users/RLE2016/Desktop/Automation/20May_Umbrella.csv")
SQL_FILE = Path("c:/Users/RLE2016/Desktop/Automation/umbrella_sql_queries.txt")
OUT_DIR  = Path("c:/Users/RLE2016/Desktop/Automation/Automation_Prototype/tools/reports")
OUT_DIR.mkdir(parents=True, exist_ok=True)

DB_CFG = dict(
    host=os.getenv("DB_HOST", ""),
    port=5432, dbname=os.getenv("DB_NAME", "data-ingestion"), user=os.getenv("DB_USER", ""), password=os.getenv("DB_PASSWORD", ""),
    sslmode="require", connect_timeout=15,
)

# Dashboard exclusion: kiosk hostnames + appliance + syntax
def is_kiosk(name: str) -> bool:
    n = (name or "").strip().lower()
    return n.startswith("hrk-") or n.startswith("krk-") or n.startswith("nsok-")


def main():
    # ---------- Load CSVs ----------
    print("Loading CSVs...")
    cmdb = pd.read_csv(CMDB_CSV, low_memory=False, encoding="cp1252")
    umb  = pd.read_csv(UMB_CSV,  low_memory=False)
    print(f"  CMDB CSV:     {len(cmdb):,} rows")
    print(f"  Umbrella CSV: {len(umb):,} rows")

    # Normalize hostnames
    cmdb["_name"] = cmdb["name"].fillna("").astype(str).str.strip().str.lower()
    umb["_host"]  = umb["label"].fillna("").astype(str).str.strip().str.lower()

    # Apply kiosk exclusion to CMDB side (same as the dashboard does)
    cmdb["_is_kiosk"] = cmdb["_name"].apply(is_kiosk)
    cmdb_clean = cmdb[~cmdb["_is_kiosk"] & (cmdb["_name"] != "")].copy()
    print(f"  CMDB after kiosk exclusion (hrk-/krk-/nsok-): {len(cmdb_clean):,}  (excluded {len(cmdb)-len(cmdb_clean):,})")

    # Dedupe by hostname so we count each device once
    cmdb_names = set(cmdb_clean["_name"].drop_duplicates())
    umb_names  = set(umb[umb["_host"] != ""]["_host"].drop_duplicates())
    both       = cmdb_names & umb_names
    only_cmdb  = cmdb_names - umb_names     # "Not Installed" — CMDB has it, Umbrella doesn't
    only_umb   = umb_names  - cmdb_names    # "No CMDB Match" — Umbrella has it, CMDB doesn't
    print(f"  CMDB unique hostnames (post-kiosk):    {len(cmdb_names):,}")
    print(f"  Umbrella unique hostnames:             {len(umb_names):,}")
    print(f"  In BOTH (CMDB ∩ Umbrella):             {len(both):,}")
    print(f"  Only in CMDB (Not Installed candidates): {len(only_cmdb):,}")
    print(f"  Only in Umbrella (No CMDB Match candidates): {len(only_umb):,}")

    # ---------- Get DB-side numbers ----------
    print()
    print("Querying DB for cross-reference...")
    conn = psycopg2.connect(**DB_CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM public.cmdb_workstations_new WHERE deleted_at IS NULL")
    db_cmdb_total = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM public.umbrella_coverage_snapshot WHERE deleted_at IS NULL")
    db_umb_total = cur.fetchone()[0]
    # The final reproducer's dashboard tile numbers
    sql = SQL_FILE.read_text(encoding="utf-8")
    final = sql.split("FINAL REPRODUCER")[1]
    start = final.index("WITH"); end = final.rindex(";") + 1
    cur.execute(final[start:end])
    cols = [d[0] for d in cur.description]
    tiles = dict(zip(cols, cur.fetchone()))
    cur.close(); conn.close()

    # ---------- Build comparison rows ----------
    rows_A = [
        ("Total rows",                   len(cmdb), db_cmdb_total, len(cmdb) - db_cmdb_total),
        ("After kiosk exclusion",        len(cmdb_clean), None, None),
        ("Unique hostnames (post-kiosk)", len(cmdb_names), None, None),
    ]
    rows_B = [
        ("CMDB unique hostnames (after kiosk exclusion)",  len(cmdb_names),  tiles.get("cmdb_workstations"),
         len(cmdb_names) - (tiles.get("cmdb_workstations") or 0)),
        ("Umbrella unique hostnames",                       len(umb_names),   db_umb_total,
         len(umb_names) - db_umb_total),
        ("In both (CMDB ∩ Umbrella)",                       len(both),        (tiles.get("cmdb_workstations") or 0) - (tiles.get("not_installed") or 0),
         len(both) - ((tiles.get("cmdb_workstations") or 0) - (tiles.get("not_installed") or 0))),
        ("Only in CMDB ('Not Installed' candidates)",       len(only_cmdb),   tiles.get("not_installed"),
         len(only_cmdb) - (tiles.get("not_installed") or 0)),
        ("Only in Umbrella ('No CMDB Match' candidates)",   len(only_umb),    tiles.get("no_cmdb_match"),
         len(only_umb) - (tiles.get("no_cmdb_match") or 0)),
    ]

    # ---------- Print + save ----------
    print()
    print("=" * 90)
    print(" SECTION A — CMDB CSV vs DB cmdb_workstations_new")
    print("=" * 90)
    print(f"  {'metric':<40} {'CSV':>10} {'DB':>10} {'Δ':>8}")
    print("  " + "-" * 70)
    for label, csv_v, db_v, delta in rows_A:
        csv_s = f"{csv_v:,}" if csv_v is not None else "—"
        db_s  = f"{db_v:,}"  if db_v  is not None else "—"
        d_s   = f"{delta:+,}" if isinstance(delta, int) else ""
        print(f"  {label:<40} {csv_s:>10} {db_s:>10} {d_s:>8}")

    print()
    print("=" * 90)
    print(" SECTION B — CMDB CSV × Umbrella CSV (vs DB dashboard tiles)")
    print("=" * 90)
    print(f"  {'metric':<48} {'CSV calc':>10} {'DB tile':>10} {'Δ':>8}")
    print("  " + "-" * 80)
    for label, csv_v, db_v, delta in rows_B:
        csv_s = f"{csv_v:,}" if csv_v is not None else "—"
        db_s  = f"{db_v:,}"  if db_v  is not None else "—"
        d_s   = f"{delta:+,}" if isinstance(delta, int) else ""
        print(f"  {label:<48} {csv_s:>10} {db_s:>10} {d_s:>8}")

    # Show 10 examples from each "only" bucket
    print()
    print(" SAMPLE 10 rows from each delta bucket (for spot-checking):")
    print()
    print("  Only in CMDB (in CMDB CSV, not in Umbrella):")
    for n in sorted(only_cmdb)[:10]:
        row = cmdb_clean[cmdb_clean["_name"] == n].iloc[0]
        print(f"     - {n[:35]:<35}  os={str(row.get('os'))[:25]:<25}  status={row.get('hardware_status','')}")
    print()
    print("  Only in Umbrella (in Umbrella CSV, not in CMDB):")
    for h in sorted(only_umb)[:10]:
        row = umb[umb["_host"] == h].iloc[0]
        print(f"     - {h[:35]:<35}  os={str(row.get('osVersionName'))[:20]:<20}  status={row.get('status','')}")

    # ---------- Save outputs ----------
    date_tag = datetime.now().strftime("%d-%m-%Y")
    csv_out  = OUT_DIR / f"cmdb_vs_umbrella_validation_{date_tag}.csv"
    html_out = OUT_DIR / f"cmdb_vs_umbrella_validation_{date_tag}.html"

    with csv_out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["section","metric","csv","db","delta"])
        for label, c, d, dl in rows_A:
            w.writerow(["A_cmdb_csv_vs_db_cmdb_table", label, c, d, dl])
        for label, c, d, dl in rows_B:
            w.writerow(["B_csv_join_vs_db_tile", label, c, d, dl])
        # raw lists for forensics
        for n in sorted(only_cmdb):
            w.writerow(["B_only_in_cmdb", n, "", "", ""])
        for h in sorted(only_umb):
            w.writerow(["B_only_in_umbrella", h, "", "", ""])

    def table_html(title, rows, csv_lbl="CSV", db_lbl="DB"):
        body = ""
        for label, c, d, dl in rows:
            csv_s = f"{c:,}" if c is not None else "—"
            db_s  = f"{d:,}"  if d  is not None else "—"
            if isinstance(dl, int):
                col = "#4ade80" if dl == 0 else "#fbbf24"
                d_s = f"{dl:+,}"
            else:
                col = "#9ca3af"; d_s = ""
            body += (f"<tr><td>{label}</td><td style='text-align:right'>{csv_s}</td>"
                     f"<td style='text-align:right'>{db_s}</td>"
                     f"<td style='text-align:right;color:{col}'>{d_s}</td></tr>\n")
        return (f"<h3 style='color:#a5b4fc;margin-top:24px'>{title}</h3>"
                f"<table><thead><tr><th>metric</th>"
                f"<th style='text-align:right'>{csv_lbl}</th><th style='text-align:right'>{db_lbl}</th>"
                f"<th style='text-align:right'>Δ</th></tr></thead><tbody>{body}</tbody></table>")

    def sample_html(title, rows_list):
        body = "".join(f"<tr><td>{r}</td></tr>" for r in rows_list[:10])
        return (f"<h4 style='color:#fbbf24;margin-top:16px'>{title}</h4>"
                f"<table style='max-width:600px'><tbody>{body}</tbody></table>")

    today_str = datetime.now().strftime("%d %b %Y · %H:%M")
    html = f"""<!doctype html><html><head><meta charset='utf-8'><title>CMDB vs Umbrella validation {today_str}</title>
<style>body{{background:#0b0d18;color:#e5e7eb;font-family:-apple-system,'Segoe UI',sans-serif;padding:32px;max-width:1100px;margin:0 auto}}
h1{{font-size:22px;margin-bottom:6px}}.meta{{color:#9ca3af;font-size:13px;margin-bottom:24px}}
table{{border-collapse:collapse;width:100%;background:#0f172a;border-radius:10px;overflow:hidden;margin-top:8px}}
th,td{{padding:10px 16px;border-bottom:1px solid #1f2937;font-size:13.5px}}
th{{background:#1f2937;color:#a5b4fc;text-align:left;font-weight:600;font-size:11px;letter-spacing:.08em;text-transform:uppercase}}
.footer{{margin-top:24px;color:#6b7280;font-size:12px}}</style></head><body>
<h1>CMDB ↔ Umbrella · Cross-Source Validation</h1>
<div class='meta'>{today_str} &nbsp;·&nbsp; SN CMDB: <code>{CMDB_CSV.name}</code> ({len(cmdb):,} rows) &nbsp;·&nbsp; Umbrella: <code>{UMB_CSV.name}</code> ({len(umb):,} rows)</div>

<h2 style='font-size:17px'>Section A — Did the DB ingest capture every CMDB row from ServiceNow?</h2>
{table_html('CMDB CSV vs DB cmdb_workstations_new', rows_A)}

<h2 style='font-size:17px;margin-top:30px'>Section B — Cross-source join (CMDB CSV × Umbrella CSV vs DB dashboard tiles)</h2>
{table_html('Per-tile reconciliation', rows_B, csv_lbl='CSV join', db_lbl='DB tile')}

<h2 style='font-size:17px;margin-top:30px'>Sample drift rows (10 each — for spot-checking)</h2>
{sample_html("Only in CMDB (Not Installed candidates) — first 10 hostnames", sorted(only_cmdb))}
{sample_html("Only in Umbrella (No CMDB Match candidates) — first 10 hostnames", sorted(only_umb))}

<div class='footer'>Filters applied to CMDB side: excluded hostnames starting with hrk- / krk- / nsok- (kiosk). Excluded short_description ILIKE 'appliance' and hosted_at ILIKE 'syntax' filters from the dashboard SQL are NOT applied here because those columns are not in the SN export — counts may differ slightly because of this.</div>
</body></html>"""
    html_out.write_text(html, encoding="utf-8")
    print()
    print(f"  csv  → {csv_out}")
    print(f"  html → {html_out}")


if __name__ == "__main__":
    main()
