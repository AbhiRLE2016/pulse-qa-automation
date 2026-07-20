"""
Append 12 more queries (2 per tool) to the KFRA vs AI Insights audit spreadsheet.
Keeps existing 12 rows untouched; adds rows 14-25.
"""
import requests, json, sys, time
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://mcp-client-qa2.example.internal"
CHAT = BASE + "/v2/chat/stream"
INSIGHTS = BASE + "/cards/v1/insights"
XLSX = r"c:\Users\RLE2016\Desktop\Automation\reports\kfra_audits\kfra_vs_ai_insights_audit.xlsx"

# New queries — 2 more per tool, covering apps not already in that tool's bucket
NEW_QUERIES = [
    ("Snyk",          "snyk vulnerabilities for nwri",            "nwri",          "vulnerability"),
    ("Snyk",          "snyk open vulnerabilities for bookfairs us","bookfairs us", "vulnerability"),
    ("SonarQube",     "code quality of cmdm",                     "schl cmdm",     "quality"),
    ("SonarQube",     "code quality for nwri",                    "nwri",          "quality"),
    ("Datadog",       "performance of sfdc",                      "sfdc",          "performance"),
    ("Datadog",       "page load time of myscholastic",           "myscholastic",  "performance"),
    ("Jira",          "open defects for cmdm",                    "schl cmdm",     "functional"),
    ("Jira",          "jira defects for bookfairs ca",            "bookfairs ca",  "functional"),
    ("Sprint",        "sprint velocity of sfdc",                  "sfdc",          "sprintdata"),
    ("Sprint",        "sprint stories for nwri",                  "nwri",          "sprintdata"),
    ("Vulnerability", "vulnerabilities for myscholastic",         "myscholastic",  "vulnerability"),
    ("Vulnerability", "high severity vulnerabilities for bookfairs us","bookfairs us","vulnerability"),
]

TOOL_COLORS = {
    "Snyk":"FFE6E6","SonarQube":"E6F2FF","Datadog":"F3E6FF",
    "Jira":"E6FFE6","Sprint":"FFF7E6","Vulnerability":"FFE6F0"
}


def call_chat(query):
    body = {"user_input":query,"user_email":"test@scholastic.com","session_id":"session_test","user_role":"SSO_AnnotetPulse_Admin","conversation_id":"session_test","model_name":"gemini-2.5-flash","include_tool_data":True,"mode":"default"}
    structured = None; ans_text = ""
    try:
        with requests.post(CHAT, json=body, headers={"Accept":"text/event-stream"}, stream=True, timeout=180) as r:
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
        return (f"[ERROR: {e}]", "")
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
                    n = f.get("number","?"); sev = f.get("severity",""); title = f.get("title","")
                    aff = f.get("affectsDetail") or f.get("affects","")
                    desc = f.get("description","") or ""
                    lines.append(f"{n}. [{sev}] {title}")
                    if aff: lines.append(f"   Affects: {aff}")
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
    return (response_text or "[no response]", kfra_text or "[no KFRA section]")


def call_insights(project, card_type, query):
    body = {"projectName":project,"cardType":card_type,"timePeriod":6,"query":query,"user_role":"SSO_AnnotetPulse_Admin"}
    try:
        r = requests.post(INSIGHTS, json=body, timeout=120)
        if r.status_code != 200: return f"[HTTP {r.status_code}] {r.text[:500]}"
        js = r.json(); ins = (js.get("top3Insights") or {}).get("insights") or []
        if not ins: return f"[no insights returned] status={js.get('status')}"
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

    # Find next empty row
    start_row = ws.max_row + 1
    print(f"Starting at row {start_row}")

    thin = Side(border_style="thin", color="CCCCCC")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    align = Alignment(vertical="top", wrap_text=True)

    for i, (tool, query, project, card_type) in enumerate(NEW_QUERIES):
        row = start_row + i
        print(f"\n[{i+1}/{len(NEW_QUERIES)}] (row {row}) {tool} · {query}")
        t0 = time.time()
        response_text, kfra_text = call_chat(query)
        t1 = time.time()
        print(f"  chat-stream: {t1-t0:.1f}s | response={len(response_text)}c kfra={len(kfra_text)}c")
        ai_text = call_insights(project, card_type, query)
        t2 = time.time()
        print(f"  insights:    {t2-t1:.1f}s | size={len(ai_text)}c")

        ws.cell(row=row, column=1, value=row-1).alignment = Alignment(horizontal="center", vertical="top")
        tool_cell = ws.cell(row=row, column=2, value=tool)
        tool_cell.font = Font(bold=True)
        tool_cell.fill = PatternFill("solid", fgColor=TOOL_COLORS.get(tool, "FFFFFF"))
        tool_cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.cell(row=row, column=3, value=query).alignment = align
        ws.cell(row=row, column=4, value=response_text).alignment = align
        ws.cell(row=row, column=5, value=ai_text).alignment = align
        ws.cell(row=row, column=6, value=kfra_text).alignment = align
        ws.cell(row=row, column=7, value="").alignment = align
        for c in range(1, 8):
            ws.cell(row=row, column=c).border = border
        ws.row_dimensions[row].height = 240

    wb.save(XLSX)
    print(f"\nSaved: {XLSX}")
    print(f"Total rows now: {ws.max_row}")


if __name__ == "__main__":
    main()
