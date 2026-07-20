import os
﻿"""
Simple version — just store the raw response per app + confirm it's coming as expected.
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
print(f"Loaded {len(APPS)} apps")

QUERY_TYPES = ["performance of {app}", "functional quality of {app}", "page load times of {app}"]


def call_intent(query):
    body = {
        "query": query, "conversation_id": "audit-conv",
        "user_email": "test@scholastic.com", "mode": "default",
        "msgHist": [], "previousQuestions": [], "cardContext": [],
        "selectedModel": "gemini-2.5-flash",
    }
    r = requests.post(INTENT, json=body, timeout=60)
    return r.status_code, (r.json() if r.status_code == 200 else None)


def verdict(query, js):
    """Check if the response 'looks right'."""
    if not js: return "FAIL: no JSON response"
    can = js.get("canonical") or {}
    projects = can.get("projects") or []
    intent = (can.get("intents") or "").lower()
    if can.get("classification") != "tools":
        return f"⚠ classification={can.get('classification')} (expected 'tools')"
    if not projects:
        return "⚠ projects is empty — classifier didn't resolve the app name"
    if "page load" in query or query.startswith("performance "):
        expected_intent = "performance"
    else:
        # "functional quality of X" → classifier returns intent="functional" (Jira/defects)
        expected_intent = "functional"
    if expected_intent not in intent:
        return f"⚠ intent='{intent}' (expected '{expected_intent}')"
    return "✓ OK"


wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Intent Audit"

headers = ["#", "App", "Query", "HTTP", "Status", "Response (JSON)"]
for c, h in enumerate(headers, start=1):
    cell = ws.cell(row=1, column=c, value=h)
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="1F4E78")
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

align_top = Alignment(vertical="top", wrap_text=True)
thin = Side(border_style="thin", color="CCCCCC")
border = Border(left=thin, right=thin, top=thin, bottom=thin)

row = 2
ok_count = 0
issues = []
for idx, app in enumerate(APPS):
    query = QUERY_TYPES[idx % 3].format(app=app)
    code, js = call_intent(query)
    v = verdict(query, js)
    if v.startswith("✓"):
        ok_count += 1
    else:
        issues.append((row - 1, app, query, v))
    print(f"[{idx+1:>2}] {app:<28} {query[:35]:<35} HTTP {code}  → {v}")

    ws.cell(row=row, column=1, value=idx + 1).alignment = Alignment(horizontal="center", vertical="top")
    ws.cell(row=row, column=2, value=app).alignment = align_top
    ws.cell(row=row, column=3, value=query).alignment = align_top
    ws.cell(row=row, column=4, value=code).alignment = align_top
    ws.cell(row=row, column=5, value=v).alignment = align_top
    ws.cell(row=row, column=6, value=json.dumps(js, indent=2, ensure_ascii=False) if js else "").alignment = align_top
    for c in range(1, 7):
        ws.cell(row=row, column=c).border = border
    ws.row_dimensions[row].height = 200
    row += 1

widths = {1: 5, 2: 26, 3: 38, 4: 7, 5: 38, 6: 90}
for col, w in widths.items():
    ws.column_dimensions[get_column_letter(col)].width = w
ws.row_dimensions[1].height = 28
ws.freeze_panes = "A2"
wb.save(OUT)

print()
print(f"Saved: {OUT}")
print(f"OK: {ok_count}/{len(APPS)}")
if issues:
    print(f"Issues ({len(issues)}):")
    for n, a, q, v in issues:
        print(f"  Row {n}: {a:<28} '{q}' → {v}")
