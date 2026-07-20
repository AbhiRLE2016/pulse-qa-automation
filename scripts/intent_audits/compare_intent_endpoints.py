"""
Compare /v2/intent vs /intent/chat-test on QA1 across 50 queries.
The chat-classifier output in both endpoints should agree.

Output: intent_compare_audit.xlsx with per-query side-by-side + verdict.
"""
import requests, json, sys, time
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://mcp-client-qa1.example.internal"
V2 = BASE + "/v2/intent"
CHAT = BASE + "/intent/chat-test"
OUT = r"c:\Users\RLE2016\Desktop\Automation\reports\intent_audits\intent_compare_audit.xlsx"

QUERIES = [
    # Performance / Datadog (8)
    "performance of sfdc", "performance of cmdm", "performance of nwri",
    "performance of myscholastic", "performance of kafka", "performance of kong",
    "performance of aem corp", "performance of classroom magazines",
    # Code quality / Sonarqube (8)
    "code quality of sfdc", "code quality of cmdm", "code quality for nwri",
    "code quality of myscholastic", "code quality of bookfairs us",
    "code coverage for kong", "maintainability for aem corp", "code reliability for ecms",
    # Functional quality / defects / Jira (8)
    "functional quality of sfdc", "functional quality of cmdm",
    "defects of nwri", "defects of myscholastic", "open defects for kong",
    "production defects for aem corp", "jira defects for kafka", "defects of bookfairs us",
    # Vulnerabilities / Wiz, Qualys (8)
    "vulnerabilities for sfdc", "vulnerabilities for cmdm",
    "high severity vulnerabilities for nwri", "critical vulnerabilities for myscholastic",
    "snyk vulnerabilities of sfdc", "snyk vulnerabilities of cmdm",
    "snyk vulnerabilities for kong", "vulnerability dependencies for kafka",
    # Page load times (6)
    "page load times of sfdc", "page load times of cmdm",
    "page load times for myscholastic", "page load times for bookfairs us",
    "page load time of aem corp", "latency times for nwri",
    # Multi-project (4)
    "compare code quality for sfdc and cmdm",
    "compare defects for nwri and myscholastic",
    "compare performance for kafka and kong",
    "compare sprint data for sfdc and cmdm",
    # Sprint / global dashboards (4)
    "sprint velocity of sfdc", "show me the overall sprint dashboard",
    "uptime percentage for bookfairs us", "mtta for aem corp",
    # Out-of-scope (4)
    "weather in Paris", "stock price of Apple",
    "how to bake a cake", "tell me a joke",
]
assert len(QUERIES) == 50, f"Expected 50, got {len(QUERIES)}"


def call_v2_intent(query):
    body = {"query": query, "conversation_id": "cmp", "user_email": "test@scholastic.com",
            "mode": "default", "msgHist": [], "previousQuestions": [], "cardContext": [],
            "selectedModel": "gemini-2.5-flash"}
    r = requests.post(V2, json=body, timeout=60)
    return r.json() if r.status_code == 200 else None


def call_chat_test(query):
    body = {"query": query, "previousQuestions": [], "msgHist": [], "mode": "default"}
    r = requests.post(CHAT, json=body, timeout=60)
    return r.json() if r.status_code == 200 else None


def extract_chat_fields(js, endpoint):
    """Pull the chat-classifier fields from each endpoint's response (same shape on both sides)."""
    if not js: return {}
    if endpoint == "v2":
        chat = js.get("chat") or {}
    else:
        chat = js.get("chatClassifierOutput") or {}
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
    diffs = []
    for k in set(a.keys()) | set(b.keys()):
        if a.get(k) != b.get(k):
            diffs.append(k)
    return diffs


wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Intent Endpoint Compare"

headers = ["#", "Query",
           "v2.classification", "chat.classification",
           "v2.applicationNames", "chat.applicationNames",
           "v2.intents", "chat.intents",
           "v2.questionType", "chat.questionType",
           "v2.isOutOfScope", "chat.isOutOfScope",
           "v2._bypassUsed", "chat._bypassUsed",
           "v2.tools", "chat.tools",
           "v2.domain", "chat.domain",
           "MATCH?", "Diff fields"]
for c, h in enumerate(headers, start=1):
    cell = ws.cell(row=1, column=c, value=h)
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="1F4E78")
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

align = Alignment(vertical="top", wrap_text=True)
thin = Side(border_style="thin", color="CCCCCC")
border = Border(left=thin, right=thin, top=thin, bottom=thin)

match_count = 0
diffs_summary = []

row = 2
for i, q in enumerate(QUERIES, start=1):
    js_v2 = call_v2_intent(q)
    js_ct = call_chat_test(q)
    a = extract_chat_fields(js_v2, "v2")
    b = extract_chat_fields(js_ct, "chat")
    differs = diff(a, b)
    is_match = len(differs) == 0
    if is_match: match_count += 1
    else: diffs_summary.append((i, q, differs))

    print(f"[{i:>2}] {q[:55]:<55} → {'MATCH' if is_match else 'DIFF: ' + ','.join(differs)}")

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
        fmt(a.get("isOutOfScope")), fmt(b.get("isOutOfScope")),
        fmt(a.get("_bypassUsed")), fmt(b.get("_bypassUsed")),
        fmt(a.get("tools")), fmt(b.get("tools")),
        fmt(a.get("domain")), fmt(b.get("domain")),
        "✓ MATCH" if is_match else "✗ DIFF",
        ", ".join(differs) if differs else "",
    ]
    for c, v in enumerate(cells, start=1):
        cc = ws.cell(row=row, column=c, value=v)
        cc.alignment = align
        cc.border = border
        if c == 19:
            cc.fill = PatternFill("solid", fgColor="E6FFE6" if is_match else "FFE6E6")
            cc.font = Font(bold=True)
    row += 1

widths = {1: 5, 2: 42, 3: 14, 4: 14, 5: 26, 6: 26, 7: 16, 8: 16, 9: 14, 10: 14, 11: 12, 12: 12, 13: 12, 14: 12, 15: 30, 16: 30, 17: 16, 18: 16, 19: 12, 20: 38}
for col, w in widths.items():
    ws.column_dimensions[get_column_letter(col)].width = w
ws.row_dimensions[1].height = 32
ws.freeze_panes = "C2"
wb.save(OUT)

print()
print(f"=== Final ===")
print(f"Match: {match_count}/{len(QUERIES)} ({100*match_count/len(QUERIES):.0f}%)")
print(f"Differ: {len(diffs_summary)}")
print(f"Saved: {OUT}")
if diffs_summary:
    print()
    print("Diff details:")
    for n, q, d in diffs_summary:
        print(f"  [{n}] {q}")
        print(f"      → diff in: {d}")
