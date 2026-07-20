"""
Round 4: another 50 queries strictly following queries_9tools.txt patterns.
Uses apps not yet covered in previous rounds.
Output: intent_compare_audit_v4.xlsx
"""
import requests, json, sys, time
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://mcp-client-qa1.example.internal"
V2 = BASE + "/v2/intent"
CHAT = BASE + "/intent/chat-test"
OUT = r"c:\Users\RLE2016\Desktop\Automation\reports\intent_audits\intent_compare_audit_v4.xlsx"

QUERIES = [
    # ===== Sonarqube (12) =====
    "Code quality for aem-corp", "Code quality for sfdc",
    "Code quality for cmdm", "Code quality for nwri",
    "Code coverage for myscholastic", "Code coverage for bookfairs us",
    "Code coverage for bookfairs ca",
    "maintainability for classroom magazines", "maintainability for kafka",
    "Code reliability for kong", "Code reliability for data lake engineering",
    "Code reliability for mqseries/messagebroker/ics",
    # ===== Jira (9) =====
    "Defects for aem-corp", "Defects for sfdc", "Defects for cmdm",
    "Open defects for nwri", "Open defects for myscholastic",
    "Production defects for bookfairs us", "Production defects for bookfairs ca",
    "Functional quality posture for classroom magazines",
    "Functional quality posture for kafka",
    # ===== Datadog (6) =====
    "Latency times for kong", "Latency times for data lake engineering",
    "Latency times for mqseries/messagebroker/ics",
    "Page load times for aem-corp", "Page load times for sfdc",
    "Page load times for cmdm",
    # ===== Statuspage / Opsgenie / Site24x7 (10) =====
    "Uptime percentage for nwri", "Uptime percentage for myscholastic",
    "Incidents for bookfairs us", "Incidents for bookfairs ca",
    "Mtta for classroom magazines", "Mtta for kafka",
    "Mttr for kong", "Mttr for data lake engineering",
    "emergency change requests for mqseries/messagebroker/ics",
    "emergency change requests for aem-corp",
    # ===== Sprint data (3) =====
    "Sprint data for sfdc", "Sprint data for cmdm", "Sprint data for nwri",
    # ===== Snyk (2) =====
    "vulnerability dependencies for myscholastic",
    "vulnerability dependencies for bookfairs us",
    # ===== Multi-app compare (5) =====
    "Compare code quality for aem-corp and sfdc",
    "Compare defects for cmdm and nwri",
    "Compare latency times for myscholastic and bookfairs us",
    "Compare sprint data for bookfairs ca and classroom magazines",
    "Compare functional quality posture for kafka and kong",
    # ===== Vulnerability analysis (2) =====
    "Show vulnerability analysis for critical severity vulnerabilities on Windows Server with type OS hosted AWS-Domestic",
    "Show vulnerability analysis for high severity vulnerabilities on Linux Server with type OS hosted OnPrem",
    # ===== 3-way compare (1) =====
    "Compare code quality for sfdc, cmdm and nwri",
]
assert len(QUERIES) == 50, f"Expected 50, got {len(QUERIES)}"


def call_v2(query):
    body = {"query": query, "conversation_id": "cmp4", "user_email": "test@scholastic.com",
            "mode": "default", "msgHist": [], "previousQuestions": [], "cardContext": [],
            "selectedModel": "gemini-2.5-flash"}
    try:
        r = requests.post(V2, json=body, timeout=60)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


def call_chat_test(query):
    body = {"query": query, "previousQuestions": [], "msgHist": [], "mode": "default"}
    try:
        r = requests.post(CHAT, json=body, timeout=60)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


def extract(js, endpoint):
    if not js: return {}
    chat = (js.get("chat") if endpoint == "v2" else js.get("chatClassifierOutput")) or {}
    bd = chat.get("_bypassDecision") or {}
    return {
        "classification":   chat.get("classification"),
        "applicationNames": tuple(chat.get("applicationNames") or []),
        "questionType":     chat.get("questionType"),
        "intents":          chat.get("intents"),
        "isOutOfScope":     bool(chat.get("isOutOfScope")),
        "outOfScopeReason": chat.get("outOfScopeReason"),
        "_bypassUsed":      bool(chat.get("_bypassUsed")),
        "canBypass":        bool(bd.get("canBypass")) if bd else None,
        "tools":            tuple(bd.get("tools") or []) if bd else None,
        "domain":           bd.get("domain") if bd else None,
    }


def diff(a, b):
    return [k for k in set(a.keys()) | set(b.keys()) if a.get(k) != b.get(k)]


def categorize(differs):
    if not differs: return "MATCH"
    if set(differs).issubset({"_bypassUsed", "canBypass", "tools", "domain"}):
        return "BYPASS-PATH ONLY"
    if "classification" in differs: return "CLASSIFICATION DIFFERS"
    if "intents" in differs: return "INTENT DIFFERS"
    if "applicationNames" in differs: return "APPS DIFFER"
    return "OTHER"


wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Intent Compare v4"
headers = ["#", "Query",
           "v2.classification", "chat.classification",
           "v2.applicationNames", "chat.applicationNames",
           "v2.intents", "chat.intents",
           "v2.questionType", "chat.questionType",
           "v2._bypassUsed", "chat._bypassUsed",
           "v2.tools", "chat.tools",
           "v2.domain", "chat.domain",
           "MATCH?", "Category", "Diff fields"]
for c, h in enumerate(headers, start=1):
    cell = ws.cell(row=1, column=c, value=h)
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="1F4E78")
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

align = Alignment(vertical="top", wrap_text=True)
thin = Side(border_style="thin", color="CCCCCC")
border = Border(left=thin, right=thin, top=thin, bottom=thin)

match_count = 0
cat_counts = {}
diffs_summary = []

row = 2
for i, q in enumerate(QUERIES, start=1):
    js_v2 = call_v2(q)
    js_ct = call_chat_test(q)
    a = extract(js_v2, "v2")
    b = extract(js_ct, "chat")
    differs = diff(a, b)
    cat = categorize(differs)
    is_match = (cat == "MATCH")
    if is_match: match_count += 1
    cat_counts[cat] = cat_counts.get(cat, 0) + 1
    if differs: diffs_summary.append((i, q, cat, differs))
    print(f"[{i:>2}] {q[:65]:<65} → {cat}")

    def fmt(v):
        if v is None: return ""
        if isinstance(v, (tuple, list)): return ",".join(str(x) for x in v)
        return str(v)

    cells = [
        i, q,
        fmt(a.get("classification")), fmt(b.get("classification")),
        fmt(a.get("applicationNames")), fmt(b.get("applicationNames")),
        fmt(a.get("intents")), fmt(b.get("intents")),
        fmt(a.get("questionType")), fmt(b.get("questionType")),
        fmt(a.get("_bypassUsed")), fmt(b.get("_bypassUsed")),
        fmt(a.get("tools")), fmt(b.get("tools")),
        fmt(a.get("domain")), fmt(b.get("domain")),
        "✓" if is_match else "✗",
        cat,
        ", ".join(differs) if differs else "",
    ]
    for c, v in enumerate(cells, start=1):
        cc = ws.cell(row=row, column=c, value=v)
        cc.alignment = align
        cc.border = border
        if c == 17:
            cc.fill = PatternFill("solid", fgColor="E6FFE6" if is_match else "FFE6E6")
            cc.font = Font(bold=True)
        if c == 18:
            if cat == "MATCH": col = "E6FFE6"
            elif cat == "BYPASS-PATH ONLY": col = "FFF7E6"
            elif "CLASSIFICATION" in cat or "INTENT" in cat: col = "FFE6E6"
            else: col = "F3E6FF"
            cc.fill = PatternFill("solid", fgColor=col)
            cc.font = Font(bold=True)
    row += 1

widths = {1: 5, 2: 60, 3: 14, 4: 14, 5: 26, 6: 26, 7: 16, 8: 16, 9: 14, 10: 14, 11: 12, 12: 12, 13: 30, 14: 30, 15: 16, 16: 16, 17: 9, 18: 22, 19: 38}
for col, w in widths.items():
    ws.column_dimensions[get_column_letter(col)].width = w
ws.row_dimensions[1].height = 32
ws.freeze_panes = "C2"
wb.save(OUT)

print()
print(f"=== Final ===")
print(f"Match: {match_count}/{len(QUERIES)} ({100*match_count/len(QUERIES):.0f}%)")
print(f"By category: {dict(cat_counts)}")
print(f"Saved: {OUT}")
for n, q, cat, d in diffs_summary:
    print(f"  [{n}] [{cat}] {q}")
    print(f"      → {d}")
