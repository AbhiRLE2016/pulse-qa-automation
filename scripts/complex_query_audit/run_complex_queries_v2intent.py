"""
Run all 100 complex queries from complex_test_queries.md against /v2/intent on QA1.
Store responses in an Excel.
"""
import requests, json, sys, time
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

V2 = "https://mcp-client-qa1.example.internal/v2/intent"
OUT = r"c:\Users\RLE2016\Desktop\Automation\reports\complex_queries\complex_queries_v2intent_responses.xlsx"

QUERIES = [
    # A — Multi-clause with conditions (15)
    ("A", "Out of all AWS-hosted apps, which one has the worst critical-vulnerability backlog, and how does it compare to the OnPrem ones?"),
    ("A", "Among teams that completed at least 3 sprints, which one shows the steepest decline in velocity?"),
    ("A", "Looking at apps with above-average code coverage, which one still has the most open critical defects?"),
    ("A", "Which applications are simultaneously failing on both code quality and defect closure rates?"),
    ("A", "Considering only apps with active incidents this month, which has the worst mttr — and is it the same team with the most production defects?"),
    ("A", "Compare vulnerability remediation pace of bookfairs us against bookfairs ca over the last quarter and tell me which side AWS WorkSpaces are slowing down."),
    ("A", "For classroom-magazines-adjacent teams, what's the trend in functional defects compared to sprint velocity?"),
    ("A", "If I exclude critical vulnerabilities older than 90 days, which app still has the worst security posture?"),
    ("A", "Which team has improved the most in code quality despite having the lowest test coverage?"),
    ("A", "Show me apps where defect closure has stagnated for 3+ sprints but critical vulnerabilities are also rising."),
    ("A", "Among the top-5 most-deployed apps, which has the fewest production incidents per release?"),
    ("A", "Which team has consistently met SLA on mttr but missed it on uptime for at least 2 of the last 4 quarters?"),
    ("A", "Compare the share of critical vs high vulnerabilities for OnPrem-Linux vs AWS-Linux, and tell me which is improving faster."),
    ("A", "Looking at apps with declining sprint velocity for 2+ sprints, which also has rising production defect counts?"),
    ("A", "Which app has both a degrading code-quality trend AND an aging critical-vulnerability backlog?"),
    # B — Indirect / conversational (15)
    ("B", "What's the story with sfdc lately? Anything to be worried about?"),
    ("B", "Give me the breakdown of where we're bleeding the most on vulnerabilities."),
    ("B", "Take me through how the bookfairs portfolio is doing this quarter."),
    ("B", "If you had to pick one app that needs the most attention right now, which one and why?"),
    ("B", "Walk me through the worst-performing apps across all our metrics."),
    ("B", "Help me prioritize — which teams should we focus on next quarter for improvement?"),
    ("B", "From a security perspective, what's keeping you up at night?"),
    ("B", "Tell me what's broken in the sprint cadence — anything looking off?"),
    ("B", "Anything weird showing up in classroom magazines this sprint?"),
    ("B", "How are we trending on the security score this month vs last?"),
    ("B", "Give me your honest assessment of cmdm's overall health."),
    ("B", "If a leadership exec asked me which app is in the worst shape, what would I say?"),
    ("B", "Where are we exposed the most in terms of critical risk?"),
    ("B", "What are the silent failures we should be worried about?"),
    ("B", "Looking at everything, what would you escalate to the CIO this week?"),
    # C — Conditional / hypothetical (10)
    ("C", "If we ignore vulnerabilities that have known mitigations, which app still has the most exposure?"),
    ("C", "Assuming we close every critical-aged-90+ vulnerability tomorrow, what would our security posture look like?"),
    ("C", "If we exclude AWS WorkSpaces from the workstation count, what does SentinelOne coverage look like?"),
    ("C", "What would the average mttr be if we exclude all P1 incidents?"),
    ("C", "If reading clubs online us and ca were merged, what would their combined sprint velocity be?"),
    ("C", "Assuming the same pace as last quarter, when will sfdc's critical-vulnerability backlog hit zero?"),
    ("C", "Pretending all Linux-OnPrem vulnerabilities were resolved, what's the next biggest risk?"),
    ("C", "If you removed the top-3 noisiest apps in OpsGenie, what would the average alert-fatigue percent be?"),
    ("C", "Suppose we doubled the sprint commitment for sfdc — what historical defect impact would that imply?"),
    ("C", "If stateprogram and state program were treated as the same app, what's their combined health?"),
    # D — Time-relative + comparison (10)
    ("D", "Compared to last quarter, who's regressed the most in code quality?"),
    ("D", "Year-over-year, which app has the steepest decline in uptime?"),
    ("D", "Versus the 3-month rolling average, which team has the most anomalous mttr today?"),
    ("D", "Which team's defect count has grown fastest week-over-week?"),
    ("D", "Show me teams whose sprint velocity dropped >20% in the last 2 sprints vs the prior 4."),
    ("D", "Compare current open critical-vulnerability count to 90 days ago across all apps."),
    ("D", "Which app saw the biggest jump in production defects between Q1 and Q2?"),
    ("D", "What's the month-on-month delta in incidents for the top 3 customer-facing apps?"),
    ("D", "Which team has shown the most week-over-week improvement in alert noise?"),
    ("D", "Compare today's vulnerability backlog age distribution vs same time last quarter."),
    # E — Cross-domain (10)
    ("E", "Which app has the best balance of code quality, low defects, and minimal security exposure?"),
    ("E", "Find a team that's strong in sprint delivery but weak in production defect management."),
    ("E", "Identify apps where SentinelOne coverage is high but Snyk vulnerabilities are also high."),
    ("E", "Which apps are dragging down the org's overall quality score across SonarQube + Jira + Snyk combined?"),
    ("E", "Show apps with strong code quality (A rating) but weak operational health (high mttr, low uptime)."),
    ("E", "Teams with high test coverage AND fewer defects AND lower vulnerability counts — the \"model citizens\"."),
    ("E", "Apps with the best DORA-style profile (high deploy frequency, low MTTR, low change-failure rate)."),
    ("E", "Cross-reference vulnerability counts with team velocity — who has remediation capacity?"),
    ("E", "Which apps have both a code-quality issue and a SentinelOne agent-status issue?"),
    ("E", "Combine Wiz, Qualys, and Snyk — which app has the highest combined security debt?"),
    # F — Vulnerability filter combos (15)
    ("F", "Show me critical OS vulnerabilities on Linux Server hosted on AWS-Domestic aged 60-90 days."),
    ("F", "Critical application vulnerabilities on Windows Server hosted OnPrem with no known fix."),
    ("F", "High severity vulnerabilities on Linux Server hosted AWS-International aged 0-30 days."),
    ("F", "Critical OS vulnerabilities older than 90 days excluding OnPrem."),
    ("F", "Aging-bucket breakdown for critical vulnerabilities on Windows Workstation."),
    ("F", "Hosted-location breakdown for high-severity application vulnerabilities."),
    ("F", "Show vulnerability aging trend for OnPrem-Linux servers."),
    ("F", "Critical+High vulnerabilities combined on AWS Linux servers."),
    ("F", "Which platform has the most critical vulnerabilities aged 90+ days?"),
    ("F", "Compare critical OS vulnerabilities for Linux-OnPrem vs Windows-OnPrem aged 60+ days."),
    ("F", "Which hosting environment has the worst vulnerability profile?"),
    ("F", "Show vulnerability count by source — Wiz vs Qualys VMDR vs Snyk."),
    ("F", "Patchable vs unpatchable split for critical severity."),
    ("F", "Top vulnerable packages across all apps from Snyk."),
    ("F", "Apps where critical vulnerabilities outweigh high severity in count."),
    # G — Anaphoric / contextual (10)
    ("G", "Which apps did I just see? Give me their defect counts."),
    ("G", "For those same apps, what's the sprint velocity?"),
    ("G", "Now compare them to the org average."),
    ("G", "From this list, which one is improving and which is regressing?"),
    ("G", "Drill into the worst one and show me what's broken."),
    ("G", "Which CVEs are driving these numbers?"),
    ("G", "Tell me who owns these applications."),
    ("G", "Are any of these on the deprecated list?"),
    ("G", "Has anyone been alerted about these?"),
    ("G", "Show me the trend graph for that one."),
    # H — Implicit grouping (10)
    ("H", "How are the \"reading clubs\" applications doing?"),
    ("H", "Compare all \"aem\" applications."),
    ("H", "What's the security posture across all customer-facing apps?"),
    ("H", "Look at all back-office services and tell me their health."),
    ("H", "Compare scholastic-internal services vs customer-facing services."),
    ("H", "Group apps by hosting environment and rank them by code quality."),
    ("H", "What's the average health score for AWS-hosted services?"),
    ("H", "Tell me about the \"bookfairs\" portfolio overall."),
    ("H", "How are all the \"mq/messaging\" related services doing?"),
    ("H", "Apps owned by the platform team — give me a summary."),
    # I — Vague (5)
    ("I", "Show me everything wrong with sfdc."),
    ("I", "Tell me what's NOT working."),
    ("I", "Anything I should know about?"),
    ("I", "Is everything okay?"),
    ("I", "Just give me the dashboard."),
]
assert len(QUERIES) == 100, f"Expected 100, got {len(QUERIES)}"


def call_v2(query):
    body = {"query": query, "conversation_id": "complex-audit", "user_email": "test@scholastic.com",
            "mode": "default", "msgHist": [], "previousQuestions": [], "cardContext": [],
            "selectedModel": "gemini-2.5-flash"}
    try:
        r = requests.post(V2, json=body, timeout=120)
        return r.status_code, (r.json() if r.status_code == 200 else None)
    except Exception as e:
        return 0, {"error": str(e)}


def extract(js):
    if not js: return {}
    can = js.get("canonical") or {}
    chat = js.get("chat") or {}
    bd = can.get("bypass") or {}
    return {
        "classification":   can.get("classification"),
        "projects":         ",".join(can.get("projects") or []),
        "intents":          can.get("intents"),
        "metricCategory":   can.get("metricCategory"),
        "questionType":     can.get("questionType"),
        "isMultiProject":   can.get("isMultiProject"),
        "outOfScope":       can.get("outOfScopeReason") is not None,
        "timePeriodDays":   str(can.get("timePeriodDays")),
        "bypass.canBypass": bd.get("canBypass"),
        "bypass.reason":    bd.get("reason"),
        "bypass.tools":     ",".join(bd.get("tools") or []),
        "bypass.domain":    bd.get("domain"),
        "source":           (js.get("meta") or {}).get("source"),
    }


SECTION_COLORS = {
    "A": "FFE6E6", "B": "E6F2FF", "C": "F3E6FF", "D": "FFF7E6",
    "E": "E6FFE6", "F": "FFE6F0", "G": "F0F0F0", "H": "FFF3E0", "I": "EEEEEE"
}

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "v2 intent — complex queries"

headers = ["#", "Section", "Query",
           "classification", "projects", "intents", "metricCategory",
           "questionType", "isMultiProject", "outOfScope", "timePeriodDays",
           "bypass.canBypass", "bypass.reason", "bypass.tools", "bypass.domain", "source",
           "HTTP", "Full Response JSON"]
for c, h in enumerate(headers, start=1):
    cell = ws.cell(row=1, column=c, value=h)
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="1F4E78")
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

align = Alignment(vertical="top", wrap_text=True)
thin = Side(border_style="thin", color="CCCCCC")
border = Border(left=thin, right=thin, top=thin, bottom=thin)

row = 2
for i, (section, query) in enumerate(QUERIES, start=1):
    code, js = call_v2(query)
    fields = extract(js)
    print(f"[{i:>3}/{len(QUERIES)}] [{section}] {query[:60]:<60} → HTTP {code} class={fields.get('classification','-')} intent={fields.get('intents','-')[:30] if fields.get('intents') else '-'}")

    ws.cell(row=row, column=1, value=i).alignment = Alignment(horizontal="center", vertical="top")
    sc = ws.cell(row=row, column=2, value=section)
    sc.alignment = Alignment(horizontal="center", vertical="center")
    sc.font = Font(bold=True)
    sc.fill = PatternFill("solid", fgColor=SECTION_COLORS.get(section, "FFFFFF"))
    ws.cell(row=row, column=3, value=query).alignment = align
    ws.cell(row=row, column=4, value=str(fields.get("classification", ""))).alignment = align
    ws.cell(row=row, column=5, value=fields.get("projects", "")).alignment = align
    ws.cell(row=row, column=6, value=str(fields.get("intents", ""))).alignment = align
    ws.cell(row=row, column=7, value=str(fields.get("metricCategory", ""))).alignment = align
    ws.cell(row=row, column=8, value=str(fields.get("questionType", ""))).alignment = align
    ws.cell(row=row, column=9, value=str(fields.get("isMultiProject", ""))).alignment = align
    ws.cell(row=row, column=10, value=str(fields.get("outOfScope", ""))).alignment = align
    ws.cell(row=row, column=11, value=str(fields.get("timePeriodDays", ""))).alignment = align
    ws.cell(row=row, column=12, value=str(fields.get("bypass.canBypass", ""))).alignment = align
    ws.cell(row=row, column=13, value=str(fields.get("bypass.reason", ""))).alignment = align
    ws.cell(row=row, column=14, value=fields.get("bypass.tools", "")).alignment = align
    ws.cell(row=row, column=15, value=str(fields.get("bypass.domain", ""))).alignment = align
    ws.cell(row=row, column=16, value=str(fields.get("source", ""))).alignment = align
    ws.cell(row=row, column=17, value=code).alignment = align
    ws.cell(row=row, column=18, value=json.dumps(js, indent=2, ensure_ascii=False)[:32000] if js else "").alignment = align
    for c in range(1, 19):
        ws.cell(row=row, column=c).border = border
    ws.row_dimensions[row].height = 200
    row += 1

    # Save every 20 rows so progress is preserved on interrupt
    if i % 20 == 0:
        wb.save(OUT)
        print(f"  → checkpoint saved at #{i}")

widths = {1: 5, 2: 9, 3: 60, 4: 15, 5: 24, 6: 30, 7: 16, 8: 14, 9: 13, 10: 11, 11: 13, 12: 12, 13: 18, 14: 38, 15: 18, 16: 16, 17: 6, 18: 90}
for col, w in widths.items():
    ws.column_dimensions[get_column_letter(col)].width = w
ws.row_dimensions[1].height = 32
ws.freeze_panes = "D2"
wb.save(OUT)
print(f"\nSaved: {OUT}")
