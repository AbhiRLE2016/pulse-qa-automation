import os
"""
Daily Umbrella validation: DB ingest vs raw console CSV export.

The right validation question: "Did the DB job capture every row from the
Umbrella console accurately?" — i.e. row-for-row comparison of the snapshot.
NOT "do the dashboard tiles match" (those involve CMDB joins + version rules
that have no CSV equivalent).

Direct comparisons (Section A):
  - total active row count
  - distribution of `status` (live agent state)
  - distribution of `lastSyncStatus` (last reported sync state)
  - OS distribution
  - latest version

Context only — DB dashboard tiles (Section B), printed for awareness:
  - cmdb_workstations / not_installed / compliant / ver_outdated / inactive / no_cmdb_match
"""
import sys, csv, re
from pathlib import Path
from datetime import datetime
import psycopg2, pandas as pd
from dotenv import load_dotenv
load_dotenv()

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CSV_PATH = Path("c:/Users/RLE2016/Desktop/Automation/20May_Umbrella.csv")
SQL_FILE = Path("c:/Users/RLE2016/Desktop/Automation/umbrella_sql_queries.txt")
OUT_DIR  = Path("c:/Users/RLE2016/Desktop/Automation/Automation_Prototype/tools/reports")
OUT_DIR.mkdir(parents=True, exist_ok=True)

DB_CFG = dict(
    host=os.getenv("DB_HOST", ""),
    port=5432, dbname=os.getenv("DB_NAME", "data-ingestion"), user=os.getenv("DB_USER", ""), password=os.getenv("DB_PASSWORD", ""),
    sslmode="require", connect_timeout=15,
)


def parse_version(v):
    if not isinstance(v, str) or not v.strip():
        return (-1, -1, -1, -1)
    parts = re.split(r"[.\-+]", v.strip())
    out = []
    for p in parts[:4]:
        try: out.append(int(p))
        except (ValueError, TypeError): out.append(-1)
    while len(out) < 4: out.append(-1)
    return tuple(out)


# --------------------- CSV side ---------------------
def csv_metrics(df: pd.DataFrame) -> dict:
    df = df.copy()
    # NOTE: lowercasing both columns because the DB stores `status` lowercased
    # ('encrypted'/'off') while the console export uses Title-case ('Encrypted'/'Off').
    # The `lastSyncStatus` column happens to match casing already but we lowercase both for safety.
    df["status"]         = df["status"].fillna("(null)").astype(str).str.lower()
    df["lastSyncStatus"] = df["lastSyncStatus"].fillna("(null)").astype(str).str.lower()
    df["version"]        = df["version"].fillna("").astype(str)

    def detect_os(row):
        ov = str(row.get("osVersionName") or "")
        if "Windows" in ov: return "windows"
        if "macOS" in ov or "OS X" in ov or "Mac OS" in ov: return "macos"
        return "other"
    df["os"] = df.apply(detect_os, axis=1)

    versions = df[df["version"].str.len() > 0]["version"].unique().tolist()
    ranked = sorted(versions, key=parse_version, reverse=True)

    return {
        "total":          len(df),
        "status_dist":    df["status"].value_counts().to_dict(),
        "lastsync_dist":  df["lastSyncStatus"].value_counts().to_dict(),
        "os_dist":        df["os"].value_counts().to_dict(),
        "latest_version": ranked[0] if ranked else None,
    }


# --------------------- DB side ---------------------
def db_metrics() -> dict:
    conn = psycopg2.connect(**DB_CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor()

    # row count (active)
    cur.execute("SELECT COUNT(*) FROM public.umbrella_coverage_snapshot WHERE deleted_at IS NULL")
    total = cur.fetchone()[0]

    # Lowercase both DB columns for case-insensitive comparison with the CSV
    cur.execute("""SELECT LOWER(COALESCE(status::text,'(null)')), COUNT(*) FROM public.umbrella_coverage_snapshot
                   WHERE deleted_at IS NULL GROUP BY 1 ORDER BY 2 DESC""")
    status_dist = {r[0]: r[1] for r in cur.fetchall()}

    cur.execute("""SELECT LOWER(COALESCE(last_sync_status::text,'(null)')), COUNT(*) FROM public.umbrella_coverage_snapshot
                   WHERE deleted_at IS NULL GROUP BY 1 ORDER BY 2 DESC""")
    lastsync_dist = {r[0]: r[1] for r in cur.fetchall()}

    cur.execute("""SELECT
                     CASE WHEN LOWER(COALESCE(os_type,'')) LIKE '%windows%' THEN 'windows'
                          WHEN LOWER(COALESCE(os_type,'')) LIKE '%mac%' THEN 'macos'
                          ELSE 'other' END,
                     COUNT(*)
                   FROM public.umbrella_coverage_snapshot WHERE deleted_at IS NULL GROUP BY 1""")
    os_dist = {r[0]: r[1] for r in cur.fetchall()}

    # Dashboard tiles via the final reproducer (for context, not validation)
    sql = SQL_FILE.read_text(encoding="utf-8")
    final = sql.split("FINAL REPRODUCER")[1]
    start = final.index("WITH"); end = final.rindex(";") + 1
    cur.execute(final[start:end])
    cols = [d[0] for d in cur.description]
    row = cur.fetchone()
    tiles = dict(zip(cols, row))

    cur.close(); conn.close()
    return dict(total=total, status_dist=status_dist, lastsync_dist=lastsync_dist,
                os_dist=os_dist, tiles=tiles)


# --------------------- Comparison ---------------------
def build_distribution_rows(csv_dist: dict, db_dist: dict, value_set=None):
    """Return rows: (value, csv_count, db_count, delta, status_text)."""
    keys = sorted(set(csv_dist.keys()) | set(db_dist.keys()),
                  key=lambda k: -(csv_dist.get(k, 0) + db_dist.get(k, 0)))
    rows = []
    for k in keys:
        c = csv_dist.get(k, 0); d = db_dist.get(k, 0)
        delta = c - d
        s = "MATCH" if delta == 0 else f"Δ {delta:+d}"
        rows.append((k, c, d, delta, s))
    return rows


def print_rows(title, rows, csv_col_label="CSV", db_col_label="DB"):
    print(f"\n  {title}")
    print(f"  {'value':<28} {csv_col_label:>10} {db_col_label:>10} {'Δ':>8}  status")
    print("  " + "-" * 70)
    for k, c, d, delta, s in rows:
        delta_s = f"{delta:+,}" if isinstance(delta, int) else ""
        print(f"  {str(k)[:28]:<28} {c:>10,} {d:>10,} {delta_s:>8}  {s}")


def main():
    print(f"Reading CSV: {CSV_PATH}")
    df = pd.read_csv(CSV_PATH, low_memory=False)
    cs = csv_metrics(df)
    print(f"  CSV total rows:     {cs['total']:,}")
    print(f"  CSV latest version: {cs['latest_version']!r}")
    print(f"\nQuerying DB...")
    db = db_metrics()
    print(f"  DB total rows:      {db['total']:,} (active, deleted_at IS NULL)")

    print()
    print("=" * 78)
    print(" SECTION A — Direct row-for-row validation (CSV vs DB)")
    print("=" * 78)

    print(f"\n  Total active rows                 CSV: {cs['total']:,}   DB: {db['total']:,}   Δ {cs['total']-db['total']:+,}")

    print_rows("`status` column (live agent state)",
               build_distribution_rows(cs["status_dist"], db["status_dist"]))
    print_rows("`lastSyncStatus` column (last reported)",
               build_distribution_rows(cs["lastsync_dist"], db["lastsync_dist"]))
    print_rows("OS distribution (derived from osVersionName / os_type)",
               build_distribution_rows(cs["os_dist"], db["os_dist"]))

    print()
    print("=" * 78)
    print(" SECTION B — DB dashboard tiles (context only, no CSV equivalent)")
    print("=" * 78)
    print()
    tiles = db["tiles"]
    print(f"  {'tile':<32} {'value':>10}")
    print("  " + "-" * 44)
    for k in ["cmdb_workstations","installed","not_installed","compliant","ver_outdated",
              "inactive","protected","not_protecting","no_cmdb_match",
              "windows_footprint","macos_footprint","coverage_pct"]:
        v = tiles.get(k)
        if v is not None:
            print(f"  {k:<32} {str(v):>10}")

    # Save outputs (CSV + HTML)
    date_tag = datetime.now().strftime("%d-%m-%Y")
    csv_out  = OUT_DIR / f"umbrella_validation_{date_tag}.csv"
    html_out = OUT_DIR / f"umbrella_validation_{date_tag}.html"

    # Write CSV
    with csv_out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["section", "metric", "value", "csv", "db", "delta", "status"])
        w.writerow(["A","total_active",       "",     cs["total"], db["total"], cs["total"]-db["total"], ""])
        for k, c, d, dl, s in build_distribution_rows(cs["status_dist"], db["status_dist"]):
            w.writerow(["A","status",         k, c, d, dl, s])
        for k, c, d, dl, s in build_distribution_rows(cs["lastsync_dist"], db["lastsync_dist"]):
            w.writerow(["A","lastSyncStatus", k, c, d, dl, s])
        for k, c, d, dl, s in build_distribution_rows(cs["os_dist"], db["os_dist"]):
            w.writerow(["A","os",             k, c, d, dl, s])
        for k, v in tiles.items():
            w.writerow(["B","dashboard_tile", k, "", v, "", "context"])

    # Write HTML
    def section_table(title, rows, c_lbl="CSV", d_lbl="DB"):
        body = ""
        for k, c, d, dl, s in rows:
            col = "#4ade80" if s == "MATCH" else "#fbbf24"
            body += (f"<tr><td>{k}</td><td style='text-align:right'>{c:,}</td>"
                     f"<td style='text-align:right'>{d:,}</td>"
                     f"<td style='text-align:right;color:{col}'>{dl:+,}</td>"
                     f"<td style='color:{col};font-weight:600'>{s}</td></tr>\n")
        return (f"<h3 style='color:#a5b4fc;margin-top:24px'>{title}</h3>"
                f"<table style='width:100%;border-collapse:collapse;background:#0f172a;border-radius:10px;overflow:hidden'>"
                f"<thead><tr><th style='text-align:left;padding:10px 16px;background:#1f2937;color:#a5b4fc'>value</th>"
                f"<th style='text-align:right;padding:10px 16px;background:#1f2937;color:#a5b4fc'>{c_lbl}</th>"
                f"<th style='text-align:right;padding:10px 16px;background:#1f2937;color:#a5b4fc'>{d_lbl}</th>"
                f"<th style='text-align:right;padding:10px 16px;background:#1f2937;color:#a5b4fc'>Δ</th>"
                f"<th style='padding:10px 16px;background:#1f2937;color:#a5b4fc'>status</th></tr></thead>"
                f"<tbody>{body}</tbody></table>")

    today_str = datetime.now().strftime("%d %b %Y · %H:%M")
    total_delta = cs["total"] - db["total"]
    tcol = "#4ade80" if total_delta == 0 else "#fbbf24"
    tiles_html = "".join(
        f"<tr><td>{k}</td><td style='text-align:right'>{v}</td></tr>"
        for k, v in tiles.items()
    )
    html = f"""<!doctype html><html><head><meta charset='utf-8'><title>Umbrella validation {today_str}</title>
<style>body{{background:#0b0d18;color:#e5e7eb;font-family:-apple-system,'Segoe UI',sans-serif;padding:32px;max-width:1100px;margin:0 auto}}
h1{{font-size:22px;margin-bottom:6px}}h3{{font-size:15px}}.meta{{color:#9ca3af;font-size:13px;margin-bottom:24px}}
table{{border-collapse:collapse;width:100%;background:#0f172a;border-radius:10px;overflow:hidden;margin-top:8px}}
th,td{{padding:10px 16px;border-bottom:1px solid #1f2937;font-size:13.5px}}
th{{background:#1f2937;color:#a5b4fc;text-align:left;font-weight:600;font-size:11px;letter-spacing:.08em;text-transform:uppercase}}
.summary{{background:linear-gradient(135deg,rgba(167,139,250,0.13),rgba(56,189,248,0.04));border:1px solid rgba(167,139,250,0.40);border-radius:14px;padding:18px 22px;margin-bottom:16px}}
.footer{{margin-top:24px;color:#6b7280;font-size:12px}}</style></head><body>
<h1>Umbrella · DB ingest vs Console Export Validation</h1>
<div class='meta'>{today_str} &nbsp;·&nbsp; DB: <code>annotet-dev / umbrella_coverage_snapshot</code> &nbsp;·&nbsp; CSV: <code>{CSV_PATH.name}</code></div>

<div class='summary'>
  <div style='font-size:11px;color:#a5b4fc;letter-spacing:.12em;text-transform:uppercase;font-weight:700;margin-bottom:6px'>Total row count</div>
  <div style='font-size:18px;color:#e5e7eb'>CSV: <strong>{cs['total']:,}</strong> &nbsp;·&nbsp; DB: <strong>{db['total']:,}</strong> &nbsp;·&nbsp; Δ <strong style='color:{tcol}'>{total_delta:+,}</strong></div>
</div>

<h2 style='color:#e5e7eb;font-size:17px;margin-top:30px'>Section A — Direct row-for-row validation</h2>
{section_table('status (live agent state)', build_distribution_rows(cs['status_dist'], db['status_dist']))}
{section_table('lastSyncStatus (last reported sync)', build_distribution_rows(cs['lastsync_dist'], db['lastsync_dist']))}
{section_table('OS distribution', build_distribution_rows(cs['os_dist'], db['os_dist']))}

<h2 style='color:#e5e7eb;font-size:17px;margin-top:30px'>Section B — DB dashboard tiles (context only)</h2>
<table style='width:auto'><thead><tr><th>tile</th><th style='text-align:right'>value</th></tr></thead>
<tbody>{tiles_html}</tbody></table>

<div class='footer'>This validation answers "did the DB capture every row from the console?". Dashboard tile differences (Compliant / Outdated / Not Installed) are not validated against the CSV because they require a CMDB join the CSV doesn't have.</div>
</body></html>"""
    html_out.write_text(html, encoding="utf-8")
    print()
    print(f"  csv  → {csv_out}")
    print(f"  html → {html_out}")


if __name__ == "__main__":
    main()
