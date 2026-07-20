"""
Round 2: another 50 UNIQUE queries (different from the first batch) against
both /v2/intent and /intent/chat-test on QA1.
Output: intent_compare_audit_v2.xlsx
"""
import requests, json, sys, time
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://mcp-client-qa1.example.internal"
V2 = BASE + "/v2/intent"
CHAT = BASE + "/intent/chat-test"
OUT = r"c:\Users\RLE2016\Desktop\Automation\reports\intent_audits\intent_compare_audit_v2.xlsx"

QUERIES = [
    # --- Production / quality variations (8) ---
    "production defects for aem corp", "production bugs in kafka",
    "quality posture for nwri", "quality summary for kong",
    "test coverage for myscholastic", "unit test coverage for bookfairs ca",
    "defect density for cmdm", "high priority defects for sfdc",
    # --- Sprint / velocity (7) ---
    "sprint dashboard for myscholastic", "sprint throughput for sfdc",
    "story points for nwri", "burndown for kafka",
    "velocity trend for cmdm", "sprint metrics for bookfairs us",
    "release readiness for kong",
    # --- Vulnerability / security (7) ---
    "open vulnerabilities for amazon mq", "zero day vulnerabilities for sfdc",
    "critical CVEs for cmdm", "patchable vulnerabilities for nwri",
    "compliance posture for myscholastic", "security findings for kafka",
    "risk assessment for kong",
    # --- Operational / uptime (7) ---
    "SLA for sfdc", "availability for cmdm",
    "response time for nwri", "error rate for myscholastic",
    "service health for kafka", "downtime for kong",
    "operational metrics for bookfairs us",
    # --- Alerts / incidents (6) ---
    "paged alerts for sfdc", "on-call incidents for cmdm",
    "alert fatigue for nwri", "open incidents for kong",
    "resolved incidents for myscholastic", "major incidents for aem corp",
    # --- Coverage / endpoints (5) ---
    "umbrella coverage for workstations", "sentinelone coverage for servers",
    "endpoint protection for laptops", "AV coverage for windows",
    "encryption status for workstations",
    # --- Multi-project / dashboards (5) ---
    "compare velocity for sfdc and cmdm",
    "compare vulnerabilities for nwri and myscholastic",
    "overall security dashboard", "global quality home",
    "enterprise risk view",
    # --- Out-of-scope (5) ---
    "who is the CEO of Scholastic", "what is the company's stock symbol",
    "what is 2 + 2", "translate this to spanish",
    "best pizza in NYC",
]
assert len(QUERIES) == 50, f"Expected 50, got {len(QUERIES)}"


def call_v2(query):
    body = {"query": query, "conversation_id": "cmp2", "user_email": "test@scholastic.com",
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
    return [k for k in set(a.keys()) | set(b.keys()) if a.get(k) != b.get(k)]


def categorize_diff(differs):
    """Classify the type of disagreement."""
    if not differs: return "MATCH"
    bypass_only = set(differs).issubset({"_bypassUsed", "canBypass", "tools", "domain"})
    if bypass_only: return "BYPASS-PATH ONLY"
    if "classification" in differs: return "CLASSIFICATION DIFFERS"
    if "intents" in differs: return "INTENT DIFFERS"
    if "applicationNames" in differs: return "APPS DIFFER"
    return "OTHER"


wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Intent Compare v2"

headers = ["#", "Query",
           "v2.classification", "chat.classification",
           "v2.applicationNames", "chat.applicationNames",
           "v2.intents", "chat.intents",
           "v2.questionType", "chat.questionType",
           "v2.isOutOfScope", "chat.isOutOfScope",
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
category_counts = {}
diffs_summary = []

row = 2
for i, q in enumerate(QUERIES, start=1):
    js_v2 = call_v2(q)
    js_ct = call_chat_test(q)
    a = extract(js_v2, "v2")
    b = extract(js_ct, "chat")
    differs = diff(a, b)
    cat = categorize_diff(differs)
    is_match = (cat == "MATCH")
    if is_match: match_count += 1
    category_counts[cat] = category_counts.get(cat, 0) + 1
    if differs: diffs_summary.append((i, q, cat, differs))
    print(f"[{i:>2}] {q[:55]:<55} → {cat}")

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
        "✓" if is_match else "✗",
        cat,
        ", ".join(differs) if differs else "",
    ]
    for c, v in enumerate(cells, start=1):
        cc = ws.cell(row=row, column=c, value=v)
        cc.alignment = align
        cc.border = border
        if c == 19:
            cc.fill = PatternFill("solid", fgColor="E6FFE6" if is_match else "FFE6E6")
            cc.font = Font(bold=True)
        if c == 20:
            if cat == "MATCH": col = "E6FFE6"
            elif cat == "BYPASS-PATH ONLY": col = "FFF7E6"
            elif "CLASSIFICATION" in cat or "INTENT" in cat: col = "FFE6E6"
            else: col = "F3E6FF"
            cc.fill = PatternFill("solid", fgColor=col)
            cc.font = Font(bold=True)
    row += 1

widths = {1: 5, 2: 42, 3: 14, 4: 14, 5: 26, 6: 26, 7: 16, 8: 16, 9: 14, 10: 14, 11: 12, 12: 12, 13: 12, 14: 12, 15: 30, 16: 30, 17: 16, 18: 16, 19: 9, 20: 22, 21: 38}
for col, w in widths.items():
    ws.column_dimensions[get_column_letter(col)].width = w
ws.row_dimensions[1].height = 32
ws.freeze_panes = "C2"
wb.save(OUT)

print()
print(f"=== Final ===")
print(f"Match: {match_count}/{len(QUERIES)} ({100*match_count/len(QUERIES):.0f}%)")
print(f"By category: {dict(category_counts)}")
print(f"Saved: {OUT}")
print()
print(f"Differences by category:")
for n, q, cat, d in diffs_summary:
    print(f"  [{n}] [{cat}] {q}")
    print(f"      → {d}")
