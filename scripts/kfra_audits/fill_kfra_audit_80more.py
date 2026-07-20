"""
Add 80 MORE queries to the KFRA vs AI Insights audit spreadsheet.
Same format: #, Tool, Query, AI Insights Response, KFRA Response
Cycles through all 36 apps with different query patterns.
"""
import requests, json, sys, time, uuid
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://mcp-client-qa2.example.internal"
CHAT = BASE + "/v2/chat/stream"
INSIGHTS = BASE + "/cards/v1/insights"
XLSX = r"c:\Users\RLE2016\Desktop\Automation\reports\kfra_audits\kfra_vs_ai_insights_audit.xlsx"

NEW_QUERIES = [
    # Snyk (13)
    ("Snyk",          "snyk vulnerabilities for aem corp",                  "aem corp",                  "quality"),
    ("Snyk",          "snyk open vulnerabilities for amazon mq",            "amazon mq",                 "quality"),
    ("Snyk",          "snyk vulnerabilities for bookfairs ca",              "bookfairs ca",              "quality"),
    ("Snyk",          "snyk open vulnerabilities for classroom magazines",  "classroom magazine",        "quality"),
    ("Snyk",          "snyk vulnerabilities for cmdm",                      "schl cmdm",                 "quality"),
    ("Snyk",          "snyk open vulnerabilities for data engineering",     "data engineering",          "quality"),
    ("Snyk",          "snyk vulnerabilities for ecms",                      "ecms",                      "quality"),
    ("Snyk",          "snyk open vulnerabilities for fatpipe pos",          "fatpipe pos",               "quality"),
    ("Snyk",          "snyk vulnerabilities for iam services",              "iam services",              "quality"),
    ("Snyk",          "snyk open vulnerabilities for kafka",                "kafka",                     "quality"),
    ("Snyk",          "snyk vulnerabilities for message bridge",            "message bridge",            "quality"),
    ("Snyk",          "snyk open vulnerabilities for myscholastic",         "myscholastic",              "quality"),
    ("Snyk",          "snyk vulnerabilities for nwri",                      "nwri",                      "quality"),
    # SonarQube (13)
    ("SonarQube",     "code quality of otm services",                       "otm services",              "quality"),
    ("SonarQube",     "sonarqube coverage for payment portal",              "payment portal",            "quality"),
    ("SonarQube",     "code quality for reading clubs online ca",           "reading clubs online ca",   "quality"),
    ("SonarQube",     "code quality of royalties",                          "royalties",                 "quality"),
    ("SonarQube",     "sonarqube coverage for sfdc",                        "sfdc",                      "quality"),
    ("SonarQube",     "code quality for stateprogram",                      "stateprogram",              "quality"),
    ("SonarQube",     "code quality of stored value",                       "stored value",              "quality"),
    ("SonarQube",     "sonarqube coverage for teachables",                  "teachables",                "quality"),
    ("SonarQube",     "code quality for wmi",                               "wmi",                       "quality"),
    ("SonarQube",     "code quality of aso_tcb",                            "aso_tcb",                   "quality"),
    ("SonarQube",     "sonarqube coverage for bookfairs us",                "bookfairs us",              "quality"),
    ("SonarQube",     "code quality for core services",                     "core services",             "quality"),
    ("SonarQube",     "code quality of data lake engineering",              "data lake engineering",     "quality"),
    # Datadog (14)
    ("Datadog",       "performance of erp services",                        "erp services",              "performance"),
    ("Datadog",       "page load time of fusion",                           "fusion",                    "performance"),
    ("Datadog",       "performance of is common services",                  "is common services",        "performance"),
    ("Datadog",       "page load time of kong",                             "kong",                      "performance"),
    ("Datadog",       "performance of mqseries/messagebroker/ics",          "mqseries/messagebroker/ics","performance"),
    ("Datadog",       "page load time of nwri",                             "nwri",                      "performance"),
    ("Datadog",       "performance of otc ebs services",                    "otc ebs services",          "performance"),
    ("Datadog",       "page load time of pmdm",                             "pmdm",                      "performance"),
    ("Datadog",       "performance of reading clubs online us",             "reading clubs online us",   "performance"),
    ("Datadog",       "page load time of sfdc",                             "sfdc",                      "performance"),
    ("Datadog",       "performance of teachables",                          "teachables",                "performance"),
    ("Datadog",       "page load time of aem enterprise",                   "aem enterprise",            "performance"),
    ("Datadog",       "performance of amazon sftp",                         "amazon sftp",               "performance"),
    ("Datadog",       "page load time of bookfairs ca",                     "bookfairs ca",              "performance"),
    # Jira (14)
    ("Jira",          "open defects for classroom magazines",               "classroom magazine",        "functional"),
    ("Jira",          "jira defects for cmdm",                              "schl cmdm",                 "functional"),
    ("Jira",          "open defects for data engineering",                  "data engineering",          "functional"),
    ("Jira",          "jira defects for ecms",                              "ecms",                      "functional"),
    ("Jira",          "open defects for fatpipe pos",                       "fatpipe pos",               "functional"),
    ("Jira",          "jira defects for iam services",                      "iam services",              "functional"),
    ("Jira",          "open defects for kafka",                             "kafka",                     "functional"),
    ("Jira",          "jira defects for message bridge",                    "message bridge",            "functional"),
    ("Jira",          "open defects for myscholastic",                      "myscholastic",              "functional"),
    ("Jira",          "jira defects for otc ebs services",                  "otc ebs services",          "functional"),
    ("Jira",          "open defects for payment portal",                    "payment portal",            "functional"),
    ("Jira",          "jira defects for reading clubs online ca",           "reading clubs online ca",   "functional"),
    ("Jira",          "open defects for royalties",                         "royalties",                 "functional"),
    ("Jira",          "jira defects for stateprogram",                      "stateprogram",              "functional"),
    # Sprint (13)
    ("Sprint",        "sprint velocity of stored value",                    "stored value",              "sprintdata"),
    ("Sprint",        "sprint stories for teachables",                      "teachables",                "sprintdata"),
    ("Sprint",        "sprint velocity of wmi",                             "wmi",                       "sprintdata"),
    ("Sprint",        "sprint stories for aem corp",                        "aem corp",                  "sprintdata"),
    ("Sprint",        "sprint velocity of amazon mq",                       "amazon mq",                 "sprintdata"),
    ("Sprint",        "sprint stories for aso_tcb",                         "aso_tcb",                   "sprintdata"),
    ("Sprint",        "sprint velocity of bookfairs us",                    "bookfairs us",              "sprintdata"),
    ("Sprint",        "sprint stories for core services",                   "core services",             "sprintdata"),
    ("Sprint",        "sprint velocity of data lake engineering",           "data lake engineering",     "sprintdata"),
    ("Sprint",        "sprint stories for erp services",                    "erp services",              "sprintdata"),
    ("Sprint",        "sprint velocity of fusion",                          "fusion",                    "sprintdata"),
    ("Sprint",        "sprint stories for is common services",              "is common services",        "sprintdata"),
    ("Sprint",        "sprint velocity of kong",                            "kong",                      "sprintdata"),
    # Vulnerability (13)
    ("Vulnerability", "vulnerabilities for mqseries/messagebroker/ics",     "mqseries/messagebroker/ics","quality"),
    ("Vulnerability", "high severity vulnerabilities for nwri",             "nwri",                      "quality"),
    ("Vulnerability", "vulnerabilities for otc ebs services",               "otc ebs services",          "quality"),
    ("Vulnerability", "high severity vulnerabilities for otm services",     "otm services",              "quality"),
    ("Vulnerability", "vulnerabilities for payment portal",                 "payment portal",            "quality"),
    ("Vulnerability", "high severity vulnerabilities for pmdm",             "pmdm",                      "quality"),
    ("Vulnerability", "vulnerabilities for reading clubs online us",        "reading clubs online us",   "quality"),
    ("Vulnerability", "high severity vulnerabilities for sfdc",             "sfdc",                      "quality"),
    ("Vulnerability", "vulnerabilities for stateprogram",                   "stateprogram",              "quality"),
    ("Vulnerability", "high severity vulnerabilities for stored value",     "stored value",              "quality"),
    ("Vulnerability", "vulnerabilities for teachables",                     "teachables",                "quality"),
    ("Vulnerability", "high severity vulnerabilities for amazon mq",        "amazon mq",                 "quality"),
    ("Vulnerability", "vulnerabilities for amazon sftp",                    "amazon sftp",               "quality"),
]
assert len(NEW_QUERIES) == 80

TOOL_COLORS = {
    "Snyk":"FFE6E6","SonarQube":"E6F2FF","Datadog":"F3E6FF",
    "Jira":"E6FFE6","Sprint":"FFF7E6","Vulnerability":"FFE6F0"
}


def call_chat(query):
    sid = f"audit-{uuid.uuid4().hex[:12]}"
    body = {"user_input": query, "user_email": "test@scholastic.com", "session_id": sid,
            "user_role": "SSO_AnnotetPulse_Admin", "conversation_id": sid,
            "model_name": "gemini-2.5-flash", "include_tool_data": True, "mode": "default"}
    structured = None; ans = ""
    try:
        with requests.post(CHAT, json=body, headers={"Accept": "text/event-stream"}, stream=True, timeout=180) as r:
            buf = ""
            for chunk in r.iter_content(chunk_size=1024, decode_unicode=True):
                if not chunk: continue
                buf += chunk
                while "\n\n" in buf:
                    block, buf = buf.split("\n\n", 1)
                    et = None; data = None
                    for line in block.split("\n"):
                        if line.startswith("event:"): et = line[6:].strip()
                        elif line.startswith("data:"): data = line[5:].strip()
                    if et == "message" and data:
                        try:
                            p = json.loads(data); t = p.get("type"); d = p.get("data")
                            if t == "answer" and isinstance(d, str): ans += d
                            elif t == "structured_answer" and isinstance(d, dict): structured = d
                        except Exception: pass
    except Exception as e:
        return f"[ERROR: {e}]"
    if structured and structured.get("sections"):
        for sec in structured["sections"]:
            if sec.get("id") == "key-findings":
                lines = []
                for f in sec.get("findings", []) or []:
                    lines.append(f"{f.get('number','?')}. [{f.get('severity','')}] {f.get('title','')}")
                    aff = f.get("affectsDetail") or f.get("affects","")
                    if aff: lines.append(f"   Affects: {aff}")
                    desc = f.get("description","") or ""
                    if desc: lines.append(f"   {desc}")
                    metrics = f.get("keyMetrics") or f.get("metrics") or []
                    if isinstance(metrics, list) and metrics:
                        lines.append("   Key Metrics:")
                        for m in metrics:
                            if isinstance(m, dict): lines.append(f"     - {json.dumps(m, default=str)}")
                            else: lines.append(f"     - {m}")
                    target = f.get("target") or f.get("recommendation") or f.get("action")
                    if target: lines.append(f"   Recommendation: {target}")
                    lines.append("")
                return "\n".join(lines).strip()
    return ans[:3000] if ans else "[no KFRA section]"


def fmt_insight(ins):
    lines = []
    sev = ins.get("severity",""); title = ins.get("title",""); desc = ins.get("description","") or ""
    lines.append(f"━━━ INSIGHT {ins.get('id','?')}: [{sev.upper()}] {title} ━━━")
    lines.append(desc)
    for ri, rec in enumerate(ins.get("recommendations", []) or [], start=1):
        lines.append("")
        lines.append(f"  ▸ RECOMMENDATION {ri}: [{rec.get('impact','')}] {rec.get('title','')}")
        lines.append(f"     {rec.get('details','') or ''}")
        metrics = rec.get("metrics", []) or []
        if metrics:
            lines.append("     Metrics:")
            for m in metrics:
                if isinstance(m, dict): lines.append(f"       • {m.get('label','')}: {m.get('value','')}")
        scen = rec.get("scenario") or {}
        bi = scen.get("businessImpact") if isinstance(scen, dict) else None
        if bi: lines.append(f"     Business Impact: ROI {bi.get('roi','-')} · Metric {bi.get('metric','-')} · Benefit: {bi.get('benefit','-')}")
    return "\n".join(lines)


def call_insights(project, card_type, query):
    body = {"projectName": project, "cardType": card_type, "timePeriod": 6,
            "query": query, "user_role": "SSO_AnnotetPulse_Admin"}
    try:
        r = requests.post(INSIGHTS, json=body, timeout=120)
        if r.status_code != 200: return f"[HTTP {r.status_code}] {r.text[:400]}"
        js = r.json(); ins = (js.get("top3Insights") or {}).get("insights") or []
        if not ins: return f"[no insights] status={js.get('status')}"
        parts = [fmt_insight(i) for i in ins]
        sq = js.get("suggestedQuestions") or []
        if sq:
            parts.append("")
            parts.append("━━━ Suggested follow-up questions ━━━")
            for s in sq:
                q = s.get("question", s) if isinstance(s, dict) else s
                parts.append(f"  • {q}")
        return "\n\n".join(parts)
    except Exception as e:
        return f"[ERROR: {e}]"


wb = openpyxl.load_workbook(XLSX)
ws = wb.active
start_row = ws.max_row + 1
print(f"Appending {len(NEW_QUERIES)} rows starting at row {start_row}")

thin = Side(border_style="thin", color="CCCCCC")
border = Border(left=thin, right=thin, top=thin, bottom=thin)
align = Alignment(vertical="top", wrap_text=True)

for i, (tool, query, project, card_type) in enumerate(NEW_QUERIES):
    row = start_row + i
    print(f"[{i+1}/{len(NEW_QUERIES)}] row {row}: {tool} · {query}")
    t0 = time.time()
    kfra = call_chat(query)
    t1 = time.time()
    ai = call_insights(project, card_type, query)
    t2 = time.time()
    print(f"  chat={t1-t0:.1f}s kfra={len(kfra)}c  |  insights={t2-t1:.1f}s ai={len(ai)}c")

    ws.cell(row=row, column=1, value=row - 1).alignment = Alignment(horizontal="center", vertical="top")
    tc = ws.cell(row=row, column=2, value=tool)
    tc.font = Font(bold=True)
    tc.fill = PatternFill("solid", fgColor=TOOL_COLORS.get(tool, "FFFFFF"))
    tc.alignment = Alignment(horizontal="center", vertical="center")
    ws.cell(row=row, column=3, value=query).alignment = align
    ws.cell(row=row, column=4, value=ai).alignment = align
    ws.cell(row=row, column=5, value=kfra).alignment = align
    for c in range(1, 6):
        ws.cell(row=row, column=c).border = border
    ws.row_dimensions[row].height = 400

    # Save every 10 rows so progress isn't lost on interruption
    if (i + 1) % 10 == 0:
        wb.save(XLSX)
        print(f"  → checkpoint saved at row {row}")

wb.save(XLSX)
print(f"\nSaved: {XLSX}")
print(f"Total rows now: {ws.max_row - 1}")
