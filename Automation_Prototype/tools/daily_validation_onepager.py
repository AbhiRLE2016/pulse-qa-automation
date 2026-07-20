import os
"""
One-page validation report — simple, no jargon, fits in a single browser view.
8 jobs across two tiers:
  Tier 1 (5 cards) - source-data reconciliation against CSV / SN exports
  Tier 2 (3 cards) - API-side reconciliation (Site24x7, OpsGenie, StatusPage)
"""
import sys
import requests
from pathlib import Path
from datetime import datetime, timezone, timedelta
import psycopg2
from dotenv import load_dotenv
load_dotenv()

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

OUT_DIR = Path("c:/Users/RLE2016/Desktop/Automation/Automation_Prototype/tools/reports")
OUT_DIR.mkdir(parents=True, exist_ok=True)
DB_CFG = dict(host=os.getenv("DB_HOST", ""), port=5432,
              dbname=os.getenv("DB_NAME", "data-ingestion"), user=os.getenv("DB_USER", ""), password=os.getenv("DB_PASSWORD", ""),
              sslmode="require", connect_timeout=30)

# --- API creds (read from env in prod; inline here to match existing pattern) ---
S24_CLIENT_ID     = os.getenv("SITE24X7_CLIENT_ID", "")
S24_CLIENT_SECRET = os.getenv("SITE24X7_CLIENT_SECRET", "")
S24_REFRESH_TOKEN = os.getenv("SITE24X7_REFRESH_TOKEN", "")
S24_TOKEN_URL     = "https://accounts.zoho.com/oauth/v2/token"
S24_API_BASE      = "https://www.site24x7.com/api"

OG_KEY    = os.getenv("OPSGENIE_API_KEY", "")
OG_BASE   = "https://api.opsgenie.com/v2"

SP_KEY    = os.getenv("STATUSPAGE_API_KEY", "")
SP_PAGE   = "ylsc03tlm5dq"
SP_BASE   = "https://api.statuspage.io/v1"


def site24x7_monitor_count():
    try:
        r = requests.post(S24_TOKEN_URL, data={
            "client_id": S24_CLIENT_ID, "client_secret": S24_CLIENT_SECRET,
            "refresh_token": S24_REFRESH_TOKEN, "grant_type": "refresh_token",
        }, timeout=20)
        tok = r.json()["access_token"]
        r = requests.get(f"{S24_API_BASE}/monitors",
                         headers={"Authorization": "Zoho-oauthtoken " + tok,
                                  "Accept": "application/json; version=2.0"}, timeout=30)
        return len(r.json().get("data", []))
    except Exception as e:
        print(f"Site24x7 API error: {e}")
        return None


def opsgenie_alert_count_on(target_date, tags):
    start_ms = int(datetime(target_date.year, target_date.month, target_date.day,
                            0, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    end_ms   = int(datetime(target_date.year, target_date.month, target_date.day,
                            23, 59, 59, tzinfo=timezone.utc).timestamp() * 1000)
    total = 0
    for tag in tags:
        q = f"tag:{tag} createdAt>={start_ms} createdAt<={end_ms}"
        try:
            r = requests.get(f"{OG_BASE}/alerts/count",
                             params={"query": q},
                             headers={"Authorization": "GenieKey " + OG_KEY},
                             timeout=30)
            total += r.json()["data"]["count"]
        except Exception as e:
            print(f"OpsGenie API error on tag {tag}: {e}")
            return None
    return total


def statuspage_incidents_in(start_iso, end_iso):
    try:
        incidents, page = [], 1
        while True:
            r = requests.get(f"{SP_BASE}/pages/{SP_PAGE}/incidents",
                             params={"page": page, "per_page": 100},
                             headers={"Authorization": "OAuth " + SP_KEY}, timeout=30)
            js = r.json()
            if not js: break
            incidents += js
            if len(js) < 100: break
            page += 1
            if page > 100: break
        return sum(1 for i in incidents
                   if start_iso <= i.get("created_at", "")[:10] <= end_iso)
    except Exception as e:
        print(f"StatusPage API error: {e}")
        return None


def main():
    # ============ TIER 1: DB pulls for the 5 CSV-reconciled buckets ============
    conn = psycopg2.connect(**DB_CFG)
    conn.set_session(readonly=True, autocommit=True)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM public.cmdb_workstations_new WHERE deleted_at IS NULL AND install_status='Installed'")
    ws = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM public.cmdb_servers WHERE deleted_at IS NULL AND install_status='Installed'")
    sv = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM public.cmdb_applications WHERE deleted_at IS NULL")
    ap = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM public.umbrella_coverage_snapshot WHERE deleted_at IS NULL")
    umb = cur.fetchone()[0]
    cur.execute("""SELECT COUNT(*) FROM public.s1_coverage_snapshot
                   WHERE deleted_at IS NULL AND machine_type IN ('desktop','laptop','server')""")
    s1 = cur.fetchone()[0]

    # ============ TIER 2: DB pulls for the 3 API-validated tools =============
    # Site24x7: distinct monitor count
    cur.execute("SELECT COUNT(DISTINCT monitor_id) FROM public.site24x7_metrics")
    s24_db = cur.fetchone()[0]

    # OpsGenie: latest DB date + total_alerts on that date
    cur.execute("SELECT MAX(recorded_date) FROM public.opsgenie_metrics")
    og_latest = cur.fetchone()[0]
    cur.execute("SELECT COALESCE(SUM(total_alerts),0) FROM public.opsgenie_metrics WHERE recorded_date=%s", (og_latest,))
    og_db = cur.fetchone()[0]
    cur.execute("SELECT DISTINCT tag FROM public.opsgenie_metrics WHERE tag IS NOT NULL")
    og_tags = [r[0] for r in cur.fetchall()]

    # StatusPage: total incidents in DB window
    cur.execute("SELECT MIN(recorded_date), MAX(recorded_date), COALESCE(SUM(total_incidents),0) FROM public.statuspage_metrics")
    sp_min, sp_max, sp_db = cur.fetchone()

    cur.close(); conn.close()

    # ============ API calls ============
    s24_api = site24x7_monitor_count()
    og_api  = opsgenie_alert_count_on(og_latest, og_tags) if og_latest and og_tags else None
    sp_api  = statuspage_incidents_in(sp_min.isoformat(), sp_max.isoformat()) if sp_min and sp_max else None

    # Source-of-truth CSV/SN totals
    sn_ws, sn_sv, sn_ap = 5350, 1640, 1917
    umb_csv, s1_csv = 5011, 7061

    today = datetime.now().strftime("%d %b %Y")
    date_tag = datetime.now().strftime("%d-%m-%Y")

    def card(title, source_label, source_n, db_n, extra=None, force_verdict=None, force_color=None):
        if source_n is None or db_n is None:
            verdict = "API/DB error"
            color = "#f87171"; bgcol = "rgba(248,113,113,0.10)"; brdcol = "rgba(248,113,113,0.30)"
            src_str = "—" if source_n is None else f"{source_n:,}"
            db_str  = "—" if db_n is None else f"{db_n:,}"
        else:
            delta = db_n - source_n
            if force_verdict is not None:
                verdict = force_verdict
                if force_color == "green":
                    color = "#4ade80"; bgcol = "rgba(74,222,128,0.10)"; brdcol = "rgba(74,222,128,0.30)"
                elif force_color == "blue":
                    color = "#7dd3fc"; bgcol = "rgba(56,189,248,0.10)"; brdcol = "rgba(56,189,248,0.30)"
                else:
                    color = "#fbbf24"; bgcol = "rgba(251,191,36,0.08)"; brdcol = "rgba(251,191,36,0.30)"
            elif delta == 0:
                verdict = "Exact match"
                color = "#4ade80"; bgcol = "rgba(74,222,128,0.10)"; brdcol = "rgba(74,222,128,0.30)"
            else:
                sign = "+" if delta > 0 else ""
                verdict = f"Off by {sign}{delta:,}"
                color = "#fbbf24"; bgcol = "rgba(251,191,36,0.08)"; brdcol = "rgba(251,191,36,0.30)"
            src_str = f"{source_n:,}"
            db_str  = f"{db_n:,}"
        extra_html = f"<div class='extra'>{extra}</div>" if extra else ""
        return f"""<div class='card'>
  <div class='title'>{title}</div>
  <div class='nums'>
    <div class='col'><div class='clab'>{source_label}</div><div class='cval'>{src_str}</div></div>
    <div class='col'><div class='clab'>Our database</div><div class='cval'>{db_str}</div></div>
  </div>
  <div class='verdict' style='background:{bgcol};color:{color};border-color:{brdcol}'>{verdict}</div>
  {extra_html}
</div>"""

    # ----- Tier 1 cards (CSV reconciliation) -----
    tier1 = [
        card("Workstations", "ServiceNow", sn_ws, ws,
             extra="Workstation records tracked in ServiceNow vs our database snapshot."),
        card("Servers", "ServiceNow", sn_sv, sv,
             extra="Installed servers tracked in ServiceNow vs our database snapshot."),
        card("Applications", "ServiceNow", sn_ap, ap,
             extra="Application records in ServiceNow vs our database snapshot."),
        card("Umbrella · endpoints", "Umbrella console", umb_csv, umb,
             extra="Umbrella endpoints from the console export vs our database snapshot."),
        card("SentinelOne · endpoints", "S1 console", s1_csv, s1,
             extra="SentinelOne endpoints from the console export vs our database snapshot."),
    ]

    # ----- Tier 2 cards (API reconciliation) -----
    # Site24x7: API total (all monitor types) vs DB distinct monitor_id (subset by design)
    s24_extra = ("DB tracks only application-monitoring types (RESTAPI / REALBROWSER / URL / HOMEPAGE). "
                 "Full API monitor list is much larger because it includes infra SERVER monitors not ingested.")
    s24_verdict = "API up · subset by design" if (s24_api and s24_db) else None

    # OpsGenie: latest-day exact-match per tracked tag
    og_extra = f"Alerts on {og_latest} across tracked tags ({', '.join(og_tags) if og_tags else '—'}). " \
               f"API and DB should match exactly for tracked tags." if og_latest else "—"

    # StatusPage: total incidents across DB window for tracked assets vs page-wide API
    sp_extra = (f"Incidents in DB window {sp_min} → {sp_max}. "
                "DB counts incidents on 15 tracked assets only; API count is page-wide.")
    sp_verdict = "API up · subset by design" if (sp_api is not None and sp_db is not None) else None

    tier2 = [
        card("Site24x7 · monitors",
             "Site24x7 API", s24_api, s24_db,
             extra=s24_extra,
             force_verdict=s24_verdict, force_color="blue"),
        card("OpsGenie · alerts (latest day)",
             "OpsGenie API", og_api, og_db,
             extra=og_extra),
        card("StatusPage · incidents",
             "StatusPage API", sp_api, sp_db,
             extra=sp_extra,
             force_verdict=sp_verdict, force_color="blue"),
    ]

    html = f"""<!doctype html>
<html><head><meta charset='utf-8'><title>Daily Validation · {today}</title>
<style>
* {{ box-sizing:border-box; margin:0; padding:0 }}
html, body {{ min-height:100% }}
body {{
  background:#06070d; color:#e5e7eb;
  font-family:-apple-system,'Segoe UI',sans-serif;
  display:flex; flex-direction:column;
  font-size:14px; line-height:1.4;
}}
body::before {{
  content:''; position:fixed; inset:0; z-index:-1;
  background:
    radial-gradient(circle at 15% 12%, rgba(167,139,250,0.16), transparent 42%),
    radial-gradient(circle at 85% 92%, rgba(56,189,248,0.10), transparent 48%);
}}
.topbar {{
  padding:14px 5vw; display:flex; justify-content:space-between; align-items:center;
  border-bottom:1px solid rgba(255,255,255,0.08); flex-shrink:0;
}}
.topbar .lab {{ color:#a78bfa; font-size:11px; letter-spacing:.18em; text-transform:uppercase; font-weight:700 }}
.topbar .meta {{ color:#6b7388; font-size:12px }}
main {{
  flex:1; min-height:0;
  padding:18px 5vw 14px;
  display:flex; flex-direction:column; gap:14px;
}}

.section-label {{
  font-size:10px; letter-spacing:.18em; text-transform:uppercase; font-weight:700;
  color:#a78bfa; margin-bottom:-4px;
}}

.cards5 {{
  display:grid; grid-template-columns:repeat(5,1fr); gap:12px;
}}
.cards3 {{
  display:grid; grid-template-columns:repeat(3,1fr); gap:12px;
}}
.card {{
  background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.10);
  border-radius:14px; padding:16px 16px 14px;
  display:flex; flex-direction:column;
  min-width:0;
}}
.card .title {{
  font-size:13.5px; font-weight:800; letter-spacing:-0.01em;
  margin-bottom:12px; color:#fff;
}}
.card .nums {{
  display:grid; grid-template-columns:1fr 1fr; gap:8px;
  padding-bottom:10px; margin-bottom:10px;
  border-bottom:1px dashed rgba(255,255,255,0.10);
}}
.card .clab {{
  font-size:9px; letter-spacing:.10em; text-transform:uppercase;
  color:#6b7388; margin-bottom:4px; font-weight:700;
}}
.card .cval {{
  font-size:22px; font-weight:800; letter-spacing:-0.025em;
  color:#fff; font-variant-numeric:tabular-nums; line-height:1;
}}
.card .verdict {{
  display:inline-block; align-self:flex-start;
  padding:4px 10px; border-radius:999px;
  font-size:10.5px; letter-spacing:.10em; text-transform:uppercase; font-weight:700;
  border:1px solid; margin-bottom:8px;
}}
.card .extra {{
  font-size:11.5px; color:#a4abc0; line-height:1.5; margin-top:auto;
}}

footer {{
  padding:10px 5vw; border-top:1px solid rgba(255,255,255,0.08);
  color:#6b7388; font-size:11px; display:flex; justify-content:space-between;
  flex-shrink:0;
}}

@media (max-width:1300px) {{
  .cards5 {{ grid-template-columns:repeat(3,1fr); }}
}}
@media (max-width:900px) {{
  .cards5, .cards3 {{ grid-template-columns:repeat(2,1fr); }}
}}
</style></head><body>

<div class='topbar'>
  <div class='lab'>Daily DB Validation · QA1</div>
  <div class='meta'>{today}  ·  Owner: QA Automation</div>
</div>

<main>
  <div class='section-label'>Tier 1 · Source-data reconciliation (CSV / SN exports)</div>
  <div class='cards5'>
    {tier1[0]}
    {tier1[1]}
    {tier1[2]}
    {tier1[3]}
    {tier1[4]}
  </div>

  <div class='section-label'>Tier 2 · API ↔ DB reconciliation</div>
  <div class='cards3'>
    {tier2[0]}
    {tier2[1]}
    {tier2[2]}
  </div>
</main>

<footer>
  <span>Source files: ServiceNow CMDB exports · Umbrella console · S1 console · Site24x7 API · OpsGenie API · StatusPage API</span>
  <span>Database: annotet-dev / data-ingestion (QA1)</span>
</footer>

</body></html>"""

    out = OUT_DIR / f"daily_onepager_{date_tag}.html"
    out.write_text(html, encoding="utf-8")
    print(f"Wrote: {out}")
    print(f"Size:  {out.stat().st_size/1024:.1f} KB")
    print()
    print("Tier 1 (CSV):  ws=%d sv=%d ap=%d umb=%d s1=%d" % (ws, sv, ap, umb, s1))
    print("Tier 2 (API):  site24x7 api=%s db=%s | opsgenie %s api=%s db=%s | statuspage api=%s db=%s"
          % (s24_api, s24_db, og_latest, og_api, og_db, sp_api, sp_db))


if __name__ == "__main__":
    main()
