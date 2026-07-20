"""
Re-run ALL 24 queries with UNIQUE session_id and conversation_id per query
to eliminate session-context cross-contamination between queries.
"""
import requests, json, sys, time, uuid
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://mcp-client-qa2.example.internal"
CHAT = BASE + "/v2/chat/stream"
INSIGHTS = BASE + "/cards/v1/insights"
XLSX = r"c:\Users\RLE2016\Desktop\Automation\reports\kfra_audits\kfra_vs_ai_insights_audit.xlsx"

ALL_QUERIES = [
    # original 12
    ("Snyk",          "snyk vulnerabilities for sfdc",                                 "sfdc",          "vulnerability"),
    ("Snyk",          "snyk open vulnerabilities for cmdm",                            "schl cmdm",     "vulnerability"),
    ("SonarQube",     "can you please pull up the code quality for the application sfdc","sfdc",        "quality"),
    ("SonarQube",     "sonarqube coverage for myscholastic",                           "myscholastic",  "quality"),
    ("Datadog",       "performance of cmdm",                                           "schl cmdm",     "performance"),
    ("Datadog",       "page load time of bookfairs us",                                "bookfairs us",  "performance"),
    ("Jira",          "open defects for nwri",                                         "nwri",          "functional"),
    ("Jira",          "jira defects for sfdc",                                         "sfdc",          "functional"),
    ("Sprint",        "sprint velocity of myscholastic",                               "myscholastic",  "sprintdata"),
    ("Sprint",        "sprint stories for bookfairs ca",                               "bookfairs ca",  "sprintdata"),
    ("Vulnerability", "vulnerabilities for sfdc",                                      "sfdc",          "vulnerability"),
    ("Vulnerability", "high severity vulnerabilities for cmdm",                        "schl cmdm",     "vulnerability"),
    # appended 12
    ("Snyk",          "snyk vulnerabilities for nwri",                                 "nwri",          "vulnerability"),
    ("Snyk",          "snyk open vulnerabilities for bookfairs us",                    "bookfairs us",  "vulnerability"),
    ("SonarQube",     "code quality of cmdm",                                          "schl cmdm",     "quality"),
    ("SonarQube",     "code quality for nwri",                                         "nwri",          "quality"),
    ("Datadog",       "performance of sfdc",                                           "sfdc",          "performance"),
    ("Datadog",       "page load time of myscholastic",                                "myscholastic",  "performance"),
    ("Jira",          "open defects for cmdm",                                         "schl cmdm",     "functional"),
    ("Jira",          "jira defects for bookfairs ca",                                 "bookfairs ca",  "functional"),
    ("Sprint",        "sprint velocity of sfdc",                                       "sfdc",          "sprintdata"),
    ("Sprint",        "sprint stories for nwri",                                       "nwri",          "sprintdata"),
    ("Vulnerability", "vulnerabilities for myscholastic",                              "myscholastic",  "vulnerability"),
    ("Vulnerability", "high severity vulnerabilities for bookfairs us",                "bookfairs us",  "vulnerability"),
]


def call_chat(query):
    """Each call uses a UNIQUE session_id + conversation_id to prevent cross-contamination."""
    fresh_id = f"audit-{uuid.uuid4().hex[:12]}"
    body = {
        "user_input": query,
        "user_email": "test@scholastic.com",
        "session_id": fresh_id,
        "user_role": "SSO_AnnotetPulse_Admin",
        "conversation_id": fresh_id,   # also unique → bypass any saved history
        "model_name": "gemini-2.5-flash",
        "include_tool_data": True,
        "mode": "default",
    }
    structured = None; ans_text = ""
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
                            if t == "answer" and isinstance(d, str): ans_text += d
                            elif t == "structured_answer" and isinstance(d, dict): structured = d
                        except Exception: pass
    except Exception as e:
        return (f"[ERROR: {e}]", "", fresh_id)
    response_text = ""; kfra_text = ""
    if structured and structured.get("sections"):
        for sec in structured["sections"]:
            sid = sec.get("id", "")
            if sid == "executive-summary":
                summ = sec.get("summary","") or ""
                qi = sec.get("quickInsight","") or ""
                response_text = summ + (f"\n\n💡 Quick Insight: {qi}" if qi else "")
            elif sid == "key-findings":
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
                kfra_text = "\n".join(lines).strip()
    if not response_text and ans_text: response_text = ans_text
    return (response_text or "[no response]", kfra_text or "[no KFRA section]", fresh_id)


def call_insights(project, card_type, query):
    body = {"projectName":project,"cardType":card_type,"timePeriod":6,"query":query,"user_role":"SSO_AnnotetPulse_Admin"}
    try:
        r = requests.post(INSIGHTS, json=body, timeout=120)
        if r.status_code != 200: return f"[HTTP {r.status_code}] {r.text[:500]}"
        js = r.json(); ins = (js.get("top3Insights") or {}).get("insights") or []
        if not ins: return f"[no insights] status={js.get('status')}"
        lines = []
        for i in ins:
            lines.append(f"{i.get('id','?')}. [{i.get('severity','')}] {i.get('title','')}")
            lines.append(f"   {i.get('description','') or ''}")
            lines.append("")
        return "\n".join(lines).strip()
    except Exception as e:
        return f"[ERROR: {e}]"


def main():
    print(f"Loading {XLSX}")
    wb = openpyxl.load_workbook(XLSX)
    ws = wb.active

    align = Alignment(vertical="top", wrap_text=True)

    for i, (tool, query, project, card_type) in enumerate(ALL_QUERIES, start=2):
        print(f"\n[{i-1}/{len(ALL_QUERIES)}] (row {i}) {tool} · {query}")
        t0 = time.time()
        response_text, kfra_text, sid = call_chat(query)
        t1 = time.time()
        print(f"  chat-stream: {t1-t0:.1f}s sid={sid} | response={len(response_text)}c kfra={len(kfra_text)}c")
        ai_text = call_insights(project, card_type, query)
        t2 = time.time()
        print(f"  insights:    {t2-t1:.1f}s | size={len(ai_text)}c")

        ws.cell(row=i, column=3, value=query).alignment = align  # ensure query col is fresh
        ws.cell(row=i, column=4, value=response_text).alignment = align
        ws.cell(row=i, column=5, value=ai_text).alignment = align
        ws.cell(row=i, column=6, value=kfra_text).alignment = align

    wb.save(XLSX)
    print(f"\nSaved: {XLSX}")


if __name__ == "__main__":
    main()
