"""
Consolidate rounds 3 + 4 (the last 100 canonical-pattern queries) into one clean report.
Output: intent_compare_last100_report.xlsx + report.html summary
"""
import openpyxl, sys
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

OUT_XLSX = r"c:\Users\RLE2016\Desktop\Automation\reports\intent_audits\intent_compare_last100_report.xlsx"

def load(path, round_label):
    wb = openpyxl.load_workbook(path)
    ws = wb.active
    rows = []
    for r in range(2, ws.max_row + 1):
        rows.append([round_label] + [ws.cell(row=r, column=c).value for c in range(1, ws.max_column + 1)])
    return rows

r3 = load(r"c:\Users\RLE2016\Desktop\Automation\reports\intent_audits\intent_compare_audit_v3.xlsx", "Round 3")
r4 = load(r"c:\Users\RLE2016\Desktop\Automation\reports\intent_audits\intent_compare_audit_v4.xlsx", "Round 4")
all_rows = r3 + r4

# Build the consolidated workbook
wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Last 100 — Combined"

headers = ["Round", "#", "Query",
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

cat_counts = {}
for i, vals in enumerate(all_rows, start=2):
    for c, v in enumerate(vals, start=1):
        cc = ws.cell(row=i, column=c, value=v)
        cc.alignment = align
        cc.border = border
    cat = vals[-2] or ""
    cat_counts[cat] = cat_counts.get(cat, 0) + 1
    # color the Category column
    cc = ws.cell(row=i, column=19)
    if cat == "MATCH": col = "E6FFE6"
    elif cat == "BYPASS-PATH ONLY": col = "FFF7E6"
    elif "CLASSIFICATION" in cat or "INTENT" in cat: col = "FFE6E6"
    elif "APPS" in cat: col = "F3E6FF"
    else: col = "FFFFFF"
    cc.fill = PatternFill("solid", fgColor=col)
    cc.font = Font(bold=True)
    # color round
    rc = ws.cell(row=i, column=1)
    rc.fill = PatternFill("solid", fgColor="E6F2FF" if "3" in str(vals[0]) else "FFF7E6")
    rc.font = Font(bold=True)

widths = {1: 9, 2: 5, 3: 60, 4: 14, 5: 14, 6: 26, 7: 26, 8: 16, 9: 16, 10: 14, 11: 14, 12: 12, 13: 12, 14: 30, 15: 30, 16: 16, 17: 16, 18: 9, 19: 22, 20: 38}
for col, w in widths.items():
    ws.column_dimensions[get_column_letter(col)].width = w
ws.row_dimensions[1].height = 32
ws.freeze_panes = "D2"

# Summary sheet
ws2 = wb.create_sheet("Summary")
ws2["A1"] = "Last 100 Queries — /v2/intent vs /intent/chat-test"
ws2["A1"].font = Font(bold=True, size=14)
ws2["A2"] = "Combined report of Round 3 + Round 4 (canonical regression/smoke patterns only)"
ws2["A2"].font = Font(italic=True, color="555555")
ws2.row_dimensions[1].height = 22
ws2.row_dimensions[2].height = 18

ws2["A4"] = "Category"; ws2["B4"] = "Count"; ws2["C4"] = "%"
for c in (1, 2, 3):
    ws2.cell(row=4, column=c).font = Font(bold=True, color="FFFFFF")
    ws2.cell(row=4, column=c).fill = PatternFill("solid", fgColor="1F4E78")

row = 5
total = sum(cat_counts.values())
order = ["MATCH", "BYPASS-PATH ONLY", "APPS DIFFER", "INTENT DIFFERS", "CLASSIFICATION DIFFERS", "OTHER"]
for cat in order:
    n = cat_counts.get(cat, 0)
    if n == 0: continue
    pct = f"{100*n/total:.0f}%"
    ws2.cell(row=row, column=1, value=cat)
    ws2.cell(row=row, column=2, value=n)
    ws2.cell(row=row, column=3, value=pct)
    if cat == "MATCH": col = "E6FFE6"
    elif cat == "BYPASS-PATH ONLY": col = "FFF7E6"
    elif "CLASSIFICATION" in cat or "INTENT" in cat: col = "FFE6E6"
    elif "APPS" in cat: col = "F3E6FF"
    else: col = "FFFFFF"
    for c in (1, 2, 3):
        ws2.cell(row=row, column=c).fill = PatternFill("solid", fgColor=col)
    row += 1

ws2.cell(row=row+1, column=1, value="TOTAL").font = Font(bold=True)
ws2.cell(row=row+1, column=2, value=total).font = Font(bold=True)

# Semantic agreement (MATCH + BYPASS-PATH ONLY = same final classification)
sem_match = cat_counts.get("MATCH", 0) + cat_counts.get("BYPASS-PATH ONLY", 0)
real_diff = total - sem_match
ws2.cell(row=row+3, column=1, value="Semantic Agreement (MATCH + bypass-only)").font = Font(bold=True)
ws2.cell(row=row+3, column=2, value=f"{sem_match} / {total} ({100*sem_match/total:.0f}%)")

ws2.cell(row=row+4, column=1, value="Real classifier disagreements").font = Font(bold=True)
ws2.cell(row=row+4, column=2, value=f"{real_diff}")

# List the disagreements
ws2.cell(row=row+6, column=1, value="REAL DISAGREEMENTS:").font = Font(bold=True, size=12)
disag_row = row+7
for vals in all_rows:
    cat = vals[-2] or ""
    if cat in ("MATCH", "BYPASS-PATH ONLY"): continue
    ws2.cell(row=disag_row, column=1, value=f"{vals[0]} #{vals[1]}")
    ws2.cell(row=disag_row, column=2, value=cat)
    ws2.cell(row=disag_row, column=3, value=vals[2])  # query
    disag_row += 1

widths2 = {1: 22, 2: 22, 3: 60}
for col, w in widths2.items():
    ws2.column_dimensions[get_column_letter(col)].width = w

wb.save(OUT_XLSX)

print(f"Total queries: {total}")
print(f"By category: {cat_counts}")
print(f"Semantic agreement: {sem_match}/{total} ({100*sem_match/total:.0f}%)")
print(f"Real disagreements: {real_diff}")
print()
print("=== Real disagreements ===")
for vals in all_rows:
    cat = vals[-2] or ""
    if cat in ("MATCH", "BYPASS-PATH ONLY"): continue
    print(f"  {vals[0]} #{vals[1]:<3} [{cat}]  {vals[2]}")
print()
print(f"Saved: {OUT_XLSX}")
