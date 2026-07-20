"""
Fill the KFRA vs AI Insights audit spreadsheet by calling:
  - /v2/chat/stream → Response (executive-summary) + KFRA (key-findings)
  - /cards/v1/insights → AI Insights (Top 3)
"""
import requests, json, sys, time
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://mcp-client-qa2.example.internal"
CHAT = BASE + "/v2/chat/stream"
INSIGHTS = BASE + "/cards/v1/insights"
XLSX = r"c:\Users\RLE2016\Desktop\Automation\reports\kfra_audits\kfra_vs_ai_insights_audit.xlsx"

QUERIES = [
    ("Snyk",          "snyk vulnerabilities for sfdc",            "sfdc",          "vulnerability"),
    ("Snyk",          "snyk open vulnerabilities for cmdm",       "schl cmdm",     "vulnerability"),
    ("SonarQube",     "can you please pull up the code quality for the application sfdc", "sfdc",  "quality"),
    ("SonarQube",     "sonarqube coverage for myscholastic",      "myscholastic",  "quality"),
    ("Datadog",       "performance of cmdm",                      "schl cmdm",     "performance"),
    ("Datadog",       "page load time of bookfairs us",           "bookfairs us",  "performance"),
    ("Jira",          "open defects for nwri",                    "nwri",          "functional"),
    ("Jira",          "jira defects for sfdc",                    "sfdc",          "functional"),
    ("Sprint",        "sprint velocity of myscholastic",          "myscholastic",  "sprintdata"),
    ("Sprint",        "sprint stories for bookfairs ca",          "bookfairs ca",  "sprintdata"),
    ("Vulnerability", "vulnerabilities for sfdc",                 "sfdc",          "vulnerability"),
    ("Vulnerability", "high severity vulnerabilities for cmdm",   "schl cmdm",     "vulnerability"),
]


def call_chat_stream(query):
    """Return (response_text, kfra_text)."""
    body = {
        "user_input": query,
        "user_email": "test@scholastic.com",
        "session_id": "session_test",
        "user_role": "SSO_AnnotetPulse_Admin",
        "conversation_id": "session_test",
        "model_name": "gemini-2.5-flash",
        "include_tool_data": True,
        "mode": "default",
    }
    structured = None
    answer_text = ""
    try:
        with requests.post(CHAT, json=body, headers={"Accept": "text/event-stream"}, stream=True, timeout=180) as r:
            buf = ""
            for chunk in r.iter_content(chunk_size=1024, decode_unicode=True):
                if not chunk:
                    continue
                buf += chunk
                while "\n\n" in buf:
                    block, buf = buf.split("\n\n", 1)
                    et = None; data = None
                    for line in block.split("\n"):
                        if line.startswith("event:"):
                            et = line[6:].strip()
                        elif line.startswith("data:"):
                            data = line[5:].strip()
                    if et == "message" and data:
                        try:
                            parsed = json.loads(data)
                            t = parsed.get("type")
                            d = parsed.get("data")
                            if t == "answer" and isinstance(d, str):
                                answer_text += d
                            elif t == "structured_answer" and isinstance(d, dict):
                                structured = d
                        except Exception:
                            pass
    except Exception as e:
        return (f"[ERROR calling chat-stream: {e}]", "")

    # Build Response from executive-summary section
    response_text = ""
    kfra_text = ""
    if structured and structured.get("sections"):
        for sec in structured["sections"]:
            sid = sec.get("id", "")
            if sid == "executive-summary":
                summ = sec.get("summary", "") or ""
                qi = sec.get("quickInsight", "") or ""
                response_text = summ
                if qi:
                    response_text += f"\n\n💡 Quick Insight: {qi}"
            elif sid == "key-findings":
                findings = sec.get("findings", []) or []
                lines = []
                for f in findings:
                    n = f.get("number", "?")
                    sev = f.get("severity", "")
                    title = f.get("title", "")
                    affects = f.get("affectsDetail") or f.get("affects", "")
                    desc = f.get("description", "")
                    lines.append(f"{n}. [{sev}] {title}")
                    if affects:
                        lines.append(f"   Affects: {affects}")
                    if desc:
                        lines.append(f"   {desc}")
                    # Also include key metrics if present
                    metrics = f.get("keyMetrics") or f.get("metrics") or []
                    if isinstance(metrics, list) and metrics:
                        lines.append("   Key Metrics:")
                        for m in metrics:
                            if isinstance(m, dict):
                                lines.append(f"     - {json.dumps(m, default=str)}")
                            else:
                                lines.append(f"     - {m}")
                    target = f.get("target") or f.get("recommendation") or f.get("action")
                    if target:
                        lines.append(f"   Recommendation: {target}")
                    lines.append("")
                kfra_text = "\n".join(lines).strip()

    # If structured wasn't returned, fall back to raw answer text
    if not response_text and answer_text:
        response_text = answer_text

    return (response_text or "[no response]", kfra_text or "[no KFRA section]")


def call_insights(project, card_type, query):
    body = {
        "projectName": project,
        "cardType": card_type,
        "timePeriod": 6,
        "query": query,
        "user_role": "SSO_AnnotetPulse_Admin",
    }
    try:
        r = requests.post(INSIGHTS, json=body, timeout=120)
        if r.status_code != 200:
            return f"[HTTP {r.status_code}]\n{r.text[:500]}"
        js = r.json()
        insights = (js.get("top3Insights") or {}).get("insights") or []
        if not insights:
            return f"[no insights returned]\nstatus={js.get('status')}"
        lines = []
        for ins in insights:
            iid = ins.get("id", "?")
            title = ins.get("title", "")
            sev = ins.get("severity", "")
            desc = ins.get("description", "") or ""
            lines.append(f"{iid}. [{sev}] {title}")
            lines.append(f"   {desc}")
            lines.append("")
        return "\n".join(lines).strip()
    except Exception as e:
        return f"[ERROR calling insights: {e}]"


def main():
    print(f"Loading {XLSX}")
    wb = openpyxl.load_workbook(XLSX)
    ws = wb.active

    # Header row is row 1, data starts at row 2
    # Columns: 1=#, 2=Tool, 3=Query, 4=Response, 5=AI Insights Response, 6=KFRA Response, 7=Comments

    align = Alignment(vertical="top", wrap_text=True)

    for i, (tool, query, project, card_type) in enumerate(QUERIES, start=2):
        print(f"\n[{i-1}/{len(QUERIES)}] {tool} · {query}")
        t0 = time.time()
        response_text, kfra_text = call_chat_stream(query)
        t1 = time.time()
        print(f"  chat-stream: {t1 - t0:.1f}s  | response={len(response_text)}c  kfra={len(kfra_text)}c")
        insights_text = call_insights(project, card_type, query)
        t2 = time.time()
        print(f"  insights:    {t2 - t1:.1f}s  | size={len(insights_text)}c")

        ws.cell(row=i, column=4, value=response_text).alignment = align
        ws.cell(row=i, column=5, value=insights_text).alignment = align
        ws.cell(row=i, column=6, value=kfra_text).alignment = align
        # row height
        ws.row_dimensions[i].height = 240

    # Widen columns for new content
    widths = {1: 5, 2: 14, 3: 35, 4: 55, 5: 65, 6: 65, 7: 45}
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w

    wb.save(XLSX)
    print(f"\nSaved: {XLSX}")


if __name__ == "__main__":
    main()
