import os
﻿"""
Hit /v2/intent on QA1 for all 36 apps × 3 query types and store results in Excel.
Query types: performance of <app>, functional of <app>, page load times of <app>.
"""
import requests, json, sys, time
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import psycopg2
from dotenv import load_dotenv
load_dotenv()

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INTENT = "https://mcp-client-qa1.example.internal/v2/intent"
OUT = r"c:\Users\RLE2016\Desktop\Automation\reports\intent_audits\intent_36_apps_audit.xlsx"

# Pull the 36 apps from DB
conn = psycopg2.connect(host=os.getenv("DB_HOST", ""), port=5432,
                       dbname=os.getenv("DB_NAME", "data-ingestion"), user=os.getenv("DB_USER", ""), password=os.getenv("DB_PASSWORD", ""),
                       sslmode="require", connect_timeout=30)
conn.set_session(readonly=True, autocommit=True)
cur = conn.cursor()
cur.execute("SELECT application_name FROM public.actual_applications ORDER BY application_name")
APPS = [r[0] for r in cur.fetchall()]
cur.close(); conn.close()
print(f"Loaded {len(APPS)} apps")

QUERY_TYPES = [
    ("performance",     "performance of {app}"),
    ("functional",      "functional of {app}"),
    ("page_load_times", "page load times of {app}"),
]
# One query per app — distribute the 3 query types across apps (round-robin).


def call_intent(query):
    body = {
        "query": query,
        "conversation_id": "audit-conv",
        "user_email": "test@scholastic.com",
        "mode": "default",
        "msgHist": [],
        "previousQuestions": [],
        "cardContext": [],
        "selectedModel": "gemini-2.5-flash",
    }
    try:
        r = requests.post(INTENT, json=body, headers={"Content-Type": "application/json", "accept": "application/json"}, timeout=60)
        return r.status_code, r.json() if r.status_code == 200 else None, r.text if r.status_code != 200 else ""
    except Exception as e:
        return 0, None, str(e)


def extract_fields(js):
    """Pick the key fields we want in the spreadsheet."""
    out = {}
    can = (js or {}).get("canonical") or {}
    bypass = can.get("bypass") or {}
    meta = (js or {}).get("meta") or {}
    out["classification"]    = can.get("classification")
    out["isOutOfScope"]      = can.get("outOfScopeReason") is not None
    out["projects"]          = ",".join(can.get("projects") or [])
    out["isMultiProject"]    = can.get("isMultiProject")
    out["questionType"]      = can.get("questionType")
    out["metricCategory"]    = can.get("metricCategory")
    out["intents"]           = can.get("intents")
    out["dashboardType"]     = can.get("dashboardType")
    out["timePeriodDays"]    = str(can.get("timePeriodDays"))
    out["bypass.canBypass"]  = bypass.get("canBypass")
    out["bypass.reason"]     = bypass.get("reason")
    out["bypass.tools"]      = ",".join(bypass.get("tools") or [])
    out["bypass.domain"]     = bypass.get("domain")
    out["source"]            = meta.get("source") or can.get("source")
    out["totalTimeMs"]       = meta.get("totalTimeMs")
    return out


def main():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Intent Audit"

    headers = ["#", "App", "Query Type", "Query", "HTTP",
               "classification", "isOutOfScope", "projects", "isMultiProject",
               "questionType", "metricCategory", "intents",
               "dashboardType", "timePeriodDays",
               "bypass.canBypass", "bypass.reason", "bypass.tools", "bypass.domain",
               "source", "totalTimeMs"]
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    align = Alignment(vertical="top", wrap_text=True)
    thin = Side(border_style="thin", color="CCCCCC")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    row = 2
    for idx, app in enumerate(APPS):
        qtype, qtemplate = QUERY_TYPES[idx % len(QUERY_TYPES)]
        query = qtemplate.format(app=app)
        t0 = time.time()
        code, js, err = call_intent(query)
        ms = (time.time() - t0) * 1000
        fields = extract_fields(js) if js else {}
        print(f"[{row-1:>3}] {app:<25} {qtype:<18} → HTTP {code}  proj={fields.get('projects','—'):<20}  intent={fields.get('intents','—')}")

        ws.cell(row=row, column=1, value=row-1).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row=row, column=2, value=app).alignment = align
        ws.cell(row=row, column=3, value=qtype).alignment = align
        ws.cell(row=row, column=4, value=query).alignment = align
        ws.cell(row=row, column=5, value=code).alignment = align
        ws.cell(row=row, column=6,  value=str(fields.get("classification",""))).alignment = align
        ws.cell(row=row, column=7,  value=str(fields.get("isOutOfScope",""))).alignment = align
        ws.cell(row=row, column=8,  value=fields.get("projects","")).alignment = align
        ws.cell(row=row, column=9,  value=str(fields.get("isMultiProject",""))).alignment = align
        ws.cell(row=row, column=10, value=str(fields.get("questionType",""))).alignment = align
        ws.cell(row=row, column=11, value=str(fields.get("metricCategory",""))).alignment = align
        ws.cell(row=row, column=12, value=str(fields.get("intents",""))).alignment = align
        ws.cell(row=row, column=13, value=str(fields.get("dashboardType",""))).alignment = align
        ws.cell(row=row, column=14, value=str(fields.get("timePeriodDays",""))).alignment = align
        ws.cell(row=row, column=15, value=str(fields.get("bypass.canBypass",""))).alignment = align
        ws.cell(row=row, column=16, value=str(fields.get("bypass.reason",""))).alignment = align
        ws.cell(row=row, column=17, value=fields.get("bypass.tools","")).alignment = align
        ws.cell(row=row, column=18, value=str(fields.get("bypass.domain",""))).alignment = align
        ws.cell(row=row, column=19, value=str(fields.get("source",""))).alignment = align
        ws.cell(row=row, column=20, value=str(fields.get("totalTimeMs",""))).alignment = align
        for c in range(1, 21):
            ws.cell(row=row, column=c).border = border
        row += 1

    widths = {1:5, 2:24, 3:16, 4:38, 5:6,
              6:14, 7:11, 8:24, 9:13, 10:13, 11:14, 12:14,
              13:14, 14:12, 15:11, 16:18, 17:42, 18:18,
              19:18, 20:11}
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "E2"

    wb.save(OUT)
    print(f"\nSaved: {OUT}")
    print(f"Total rows: {row - 2}")


if __name__ == "__main__":
    main()
