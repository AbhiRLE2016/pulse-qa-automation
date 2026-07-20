import os
﻿"""
Full audit: 6 metric types × 36 apps = 216 queries against /v2/intent on QA1.
Stores raw JSON response per row + verdict.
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

conn = psycopg2.connect(host=os.getenv("DB_HOST", ""), port=5432,
                       dbname=os.getenv("DB_NAME", "data-ingestion"), user=os.getenv("DB_USER", ""), password=os.getenv("DB_PASSWORD", ""),
                       sslmode="require", connect_timeout=30)
conn.set_session(readonly=True, autocommit=True)
cur = conn.cursor()
cur.execute("SELECT application_name FROM public.actual_applications ORDER BY application_name")
APPS = [r[0] for r in cur.fetchall()]
cur.close(); conn.close()

# (metric_label, query_template, expected_intent_keyword)
METRICS = [
    ("performance",         "performance of {app}",          "performance"),
    ("functional_quality",  "functional quality of {app}",   "functional"),
    ("page_load_times",     "page load times of {app}",      "performance"),
    ("code_quality",        "code quality of {app}",         "quality"),
    ("snyk_vulnerabilities","snyk vulnerabilities of {app}", "snyk"),
    ("defects",             "defects of {app}",              "functional"),
]


def call_intent(query):
    body = {"query": query, "conversation_id": "audit-conv", "user_email": "test@scholastic.com",
            "mode": "default", "msgHist": [], "previousQuestions": [], "cardContext": [],
            "selectedModel": "gemini-2.5-flash"}
    try:
        r = requests.post(INTENT, json=body, timeout=60)
        return r.status_code, (r.json() if r.status_code == 200 else None)
    except Exception as e:
        return 0, None


def verdict(js, expected_intent, metric):
    if not js: return "FAIL: no JSON"
    can = js.get("canonical") or {}
    if can.get("classification") != "tools":
        return f"⚠ classification={can.get('classification')}"
    if not (can.get("projects") or []):
        return "⚠ projects empty"
    intent = (can.get("intents") or "").lower()
    # "defects" intent is a valid classification for defects/functional queries
    if metric == "defects" and "defects" in intent:
        return "✓ OK"
    if expected_intent.lower() not in intent:
        return f"⚠ intent='{intent}' (expected '{expected_intent}')"
    return "✓ OK"


wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Intent Audit"

# Color per metric
COLORS = {
    "performance":         "F3E6FF",
    "functional_quality":  "E6FFE6",
    "page_load_times":     "FFE6F0",
    "code_quality":        "E6F2FF",
    "snyk_vulnerabilities":"FFE6E6",
    "defects":             "FFF7E6",
}

headers = ["#", "App", "Metric", "Query", "Verdict", "Response (JSON)"]
for c, h in enumerate(headers, start=1):
    cell = ws.cell(row=1, column=c, value=h)
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="1F4E78")
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

align = Alignment(vertical="top", wrap_text=True)
thin = Side(border_style="thin", color="CCCCCC")
border = Border(left=thin, right=thin, top=thin, bottom=thin)

row = 2
ok = 0
issues = []
for metric, qtemplate, expected in METRICS:
    print(f"\n=== Metric: {metric} ===")
    for app in APPS:
        query = qtemplate.format(app=app)
        code, js = call_intent(query)
        v = verdict(js, expected, metric)
        if v.startswith("✓"):
            ok += 1
        else:
            issues.append((row - 1, metric, app, query, v))
        can = (js or {}).get("canonical") or {}
        print(f"  [{row-1:>3}] {app:<26} → {v}  intent='{(can.get('intents') or '-')[:30]}'  proj='{','.join(can.get('projects') or [])[:25]}'")

        ws.cell(row=row, column=1, value=row - 1).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row=row, column=2, value=app).alignment = align
        mc = ws.cell(row=row, column=3, value=metric)
        mc.alignment = align
        mc.fill = PatternFill("solid", fgColor=COLORS.get(metric, "FFFFFF"))
        mc.font = Font(bold=True)
        ws.cell(row=row, column=4, value=query).alignment = align
        ws.cell(row=row, column=5, value=v).alignment = align
        ws.cell(row=row, column=6, value=json.dumps(js, indent=2, ensure_ascii=False) if js else "").alignment = align
        for c in range(1, 7):
            ws.cell(row=row, column=c).border = border
        ws.row_dimensions[row].height = 180
        row += 1

widths = {1: 5, 2: 26, 3: 22, 4: 42, 5: 28, 6: 100}
for col, w in widths.items():
    ws.column_dimensions[get_column_letter(col)].width = w
ws.row_dimensions[1].height = 28
ws.freeze_panes = "A2"
wb.save(OUT)

print(f"\nSaved: {OUT}")
print(f"OK: {ok}/{row-2}")
print(f"Issues: {len(issues)}")
for n, metric, app, query, v in issues:
    print(f"  Row {n}: [{metric}] {app:<28} '{query}' → {v}")
