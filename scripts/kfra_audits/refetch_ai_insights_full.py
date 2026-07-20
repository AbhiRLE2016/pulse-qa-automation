"""
Re-fetch AI Insights for all 24 rows, capturing the FULL structure:
- title + severity + description
- ALL recommendations (not just one)
- impact, details, metrics for each recommendation
- business impact summary
"""
import requests, json, sys, time
import openpyxl
from openpyxl.styles import Alignment

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSIGHTS = "https://mcp-client-qa2.example.internal/cards/v1/insights"
XLSX = r"c:\Users\RLE2016\Desktop\Automation\reports\kfra_audits\kfra_vs_ai_insights_audit.xlsx"

# (row, project, cardType, query)
TARGETS = [
    (2,  "sfdc",         "quality",      "snyk vulnerabilities for sfdc"),
    (3,  "schl cmdm",    "quality",      "snyk open vulnerabilities for cmdm"),
    (4,  "sfdc",         "quality",      "can you please pull up the code quality for the application sfdc"),
    (5,  "myscholastic", "quality",      "sonarqube coverage for myscholastic"),
    (6,  "schl cmdm",    "performance",  "performance of cmdm"),
    (7,  "bookfairs us", "performance",  "page load time of bookfairs us"),
    (8,  "nwri",         "functional",   "open defects for nwri"),
    (9,  "sfdc",         "functional",   "jira defects for sfdc"),
    (10, "myscholastic", "sprintdata",   "sprint velocity of myscholastic"),
    (11, "bookfairs ca", "sprintdata",   "sprint stories for bookfairs ca"),
    (12, "sfdc",         "vulnerability","vulnerabilities for sfdc"),
    (13, "schl cmdm",    "vulnerability","high severity vulnerabilities for cmdm"),
    (14, "nwri",         "quality",      "snyk vulnerabilities for nwri"),
    (15, "bookfairs us", "quality",      "snyk open vulnerabilities for bookfairs us"),
    (16, "schl cmdm",    "quality",      "code quality of cmdm"),
    (17, "nwri",         "quality",      "code quality for nwri"),
    (18, "sfdc",         "performance",  "performance of sfdc"),
    (19, "myscholastic", "performance",  "page load time of myscholastic"),
    (20, "schl cmdm",    "functional",   "open defects for cmdm"),
    (21, "bookfairs ca", "functional",   "jira defects for bookfairs ca"),
    (22, "sfdc",         "sprintdata",   "sprint velocity of sfdc"),
    (23, "nwri",         "sprintdata",   "sprint stories for nwri"),
    (24, "myscholastic", "vulnerability","vulnerabilities for myscholastic"),
    (25, "bookfairs us", "vulnerability","high severity vulnerabilities for bookfairs us"),
]


def fmt_insight(ins):
    lines = []
    sev = ins.get("severity", "")
    title = ins.get("title", "")
    desc = ins.get("description", "") or ""
    lines.append(f"━━━ INSIGHT {ins.get('id','?')}: [{sev.upper()}] {title} ━━━")
    lines.append(desc)
    recs = ins.get("recommendations", []) or []
    for ri, rec in enumerate(recs, start=1):
        impact = rec.get("impact", "")
        rtitle = rec.get("title", "")
        rdetails = rec.get("details", "") or ""
        lines.append("")
        lines.append(f"  ▸ RECOMMENDATION {ri}: [{impact}] {rtitle}")
        lines.append(f"     {rdetails}")
        metrics = rec.get("metrics", []) or []
        if metrics:
            lines.append("     Metrics:")
            for m in metrics:
                if isinstance(m, dict):
                    lines.append(f"       • {m.get('label','')}: {m.get('value','')}")
        scen = rec.get("scenario") or {}
        if scen:
            bi = scen.get("businessImpact") or {}
            if bi:
                lines.append(f"     Business Impact: ROI {bi.get('roi','-')} · Metric {bi.get('metric','-')} · Benefit: {bi.get('benefit','-')}")
    return "\n".join(lines)


def call_insights(project, card_type, query):
    body = {
        "projectName": project, "cardType": card_type,
        "timePeriod": 6, "query": query,
        "user_role": "SSO_AnnotetPulse_Admin",
    }
    try:
        r = requests.post(INSIGHTS, json=body, timeout=120)
        if r.status_code != 200:
            return f"[HTTP {r.status_code}] {r.text[:400]}"
        js = r.json()
        ins = (js.get("top3Insights") or {}).get("insights") or []
        if not ins:
            return f"[no insights] status={js.get('status')}"
        # Also include suggested questions if present
        out = []
        for i in ins:
            out.append(fmt_insight(i))
        suggested = js.get("suggestedQuestions") or []
        if suggested:
            out.append("")
            out.append("━━━ Suggested follow-up questions ━━━")
            for sq in suggested:
                if isinstance(sq, dict):
                    out.append(f"  • {sq.get('question', sq)}")
                else:
                    out.append(f"  • {sq}")
        return "\n\n".join(out)
    except Exception as e:
        return f"[ERROR: {e}]"


def main():
    wb = openpyxl.load_workbook(XLSX)
    ws = wb.active
    align = Alignment(vertical="top", wrap_text=True)
    for row, proj, ct, query in TARGETS:
        print(f"[Row {row}] {query[:50]:<50} project={proj}  cardType={ct}")
        t0 = time.time()
        ai = call_insights(proj, ct, query)
        print(f"  {time.time()-t0:.1f}s  size={len(ai)}c  rows_in_text={ai.count('━━━ INSIGHT')}/3")
        ws.cell(row=row, column=5, value=ai).alignment = align
        ws.row_dimensions[row].height = 400
    wb.save(XLSX)
    print(f"\nSaved {XLSX}")


if __name__ == "__main__":
    main()
