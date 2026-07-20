"""
Build a 3-env phase-1 regression report: 108 queries × QA1/QA2/PROD side-by-side status.
Output: regression/runs/03-06-2026/Phase1_Status_Report.html
"""
import openpyxl, html, os, sys
from collections import defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(r"c:\Users\RLE2016\Desktop\Automation\Automation_Prototype")
DATE = "03-06-2026"
OUT_DIR = BASE / "regression" / "runs" / DATE
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT = OUT_DIR / "Phase1_Status_Report.html"


def load_env(env):
    p = BASE / f"{env}_regression" / "runs" / DATE / "_progress.xlsx"
    if not p.exists(): return {}
    wb = openpyxl.load_workbook(p)
    ws = wb.active
    rows = {}
    for r in range(2, ws.max_row + 1):
        bucket = ws.cell(row=r, column=2).value or ""
        app = ws.cell(row=r, column=3).value or ""
        query = ws.cell(row=r, column=5).value or ""
        status = ws.cell(row=r, column=6).value or ""
        shots = ws.cell(row=r, column=7).value or 0
        rows[(bucket, app, query)] = {"status": status, "shots": shots}
    return rows


qa1 = load_env("qa1")
qa2 = load_env("qa2")
prod = load_env("prod")

# Build union of all queries (in case of progress differences)
all_keys = set(qa1.keys()) | set(qa2.keys()) | set(prod.keys())
keys_sorted = sorted(all_keys, key=lambda k: (k[0], k[2], k[1]))

# Count statuses per env
def count_env(env_rows):
    c = defaultdict(int)
    for v in env_rows.values():
        c[v["status"]] += 1
    return c

c1, c2, cp = count_env(qa1), count_env(qa2), count_env(prod)


def color(status):
    if status == "OK": return "#4ade80"
    if status == "TIMEOUT": return "#fbbf24"
    if status == "SKIPPED_CLIENT_ERROR": return "#f87171"
    if status == "LEFT_EMPTY": return "#a78bfa"
    if status == "ERROR": return "#fb7185"
    return "#6b7388"


def cell(env_data, key):
    if key not in env_data:
        return '<td style="color:#444">—</td>'
    s = env_data[key]["status"]; sh = env_data[key]["shots"]
    c = color(s)
    return f'<td style="color:{c};background:rgba(255,255,255,0.02);font-family:monospace;font-size:11px;padding:6px 10px;white-space:nowrap">{html.escape(s)}<br><span style="color:#6b7388;font-size:10px">{sh} shot{"s" if sh != 1 else ""}</span></td>'


parts = []
parts.append(f"""<!doctype html>
<html><head><meta charset='utf-8'><title>Phase-1 Regression Status — {DATE}</title>
<style>
* {{ box-sizing:border-box; margin:0; padding:0 }}
body {{ font-family:-apple-system,'Segoe UI',sans-serif; background:#0c0f17; color:#e5e7eb; padding:20px; font-size:13px; line-height:1.4 }}
h1 {{ font-size:22px; letter-spacing:-0.02em; margin-bottom:6px; color:#fff }}
.sub {{ color:#6b7388; font-size:12px; margin-bottom:18px }}
.summary {{ display:flex; gap:16px; margin-bottom:24px; flex-wrap:wrap }}
.card {{ background:#111623; border:1px solid rgba(255,255,255,0.08); border-radius:8px; padding:14px 18px; min-width:180px }}
.card .env {{ font-size:11px; letter-spacing:.18em; text-transform:uppercase; color:#a78bfa; margin-bottom:6px; font-weight:700 }}
.card .total {{ font-size:24px; font-weight:800; color:#fff; margin-bottom:6px }}
.card .breakdown {{ font-size:11px; color:#a4abc0; line-height:1.6 }}
.card .breakdown span {{ margin-right:8px }}
table {{ width:100%; border-collapse:separate; border-spacing:0; background:#0a0d15; border:1px solid rgba(255,255,255,0.06) }}
th {{ background:#1f2530; color:#fff; padding:10px; font-size:11px; font-weight:700; letter-spacing:.10em; text-transform:uppercase; text-align:left; position:sticky; top:0 }}
td {{ padding:6px 10px; border-bottom:1px solid rgba(255,255,255,0.04); vertical-align:top }}
.bucket {{ color:#a78bfa; font-weight:700; font-size:10px; letter-spacing:.10em; text-transform:uppercase }}
.app {{ color:#7dd3fc; font-weight:600 }}
.qtxt {{ color:#e5e7eb }}
</style></head><body>
<h1>Phase-1 Regression Status</h1>
<div class='sub'>Date: {DATE} · Tools: StatusPage incidents + OpsGenie (mtta/mttr) × 36 apps = 108 queries per env</div>

<div class='summary'>""")

for env_name, c, total_env in [("QA1", c1, sum(c1.values())), ("QA2", c2, sum(c2.values())), ("PROD", cp, sum(cp.values()))]:
    breakdown = "  ".join(f"<span style='color:{color(s)}'>{s}: {n}</span>" for s, n in sorted(c.items(), key=lambda x: -x[1]))
    parts.append(f"""<div class='card'>
  <div class='env'>{env_name}</div>
  <div class='total'>{total_env} / 108</div>
  <div class='breakdown'>{breakdown}</div>
</div>""")

parts.append("</div>")
parts.append("<table><thead><tr><th>#</th><th>Bucket</th><th>App</th><th>Query</th><th>QA1</th><th>QA2</th><th>PROD</th></tr></thead><tbody>")

for i, key in enumerate(keys_sorted, start=1):
    bucket, app, query = key
    parts.append(f"<tr>")
    parts.append(f"<td style='color:#6b7388'>{i}</td>")
    parts.append(f"<td class='bucket'>{html.escape(bucket)}</td>")
    parts.append(f"<td class='app'>{html.escape(app)}</td>")
    parts.append(f"<td class='qtxt'>{html.escape(query)}</td>")
    parts.append(cell(qa1, key))
    parts.append(cell(qa2, key))
    parts.append(cell(prod, key))
    parts.append("</tr>")

parts.append("</tbody></table></body></html>")
OUT.write_text("\n".join(parts), encoding="utf-8")
print(f"Wrote: {OUT}")
print(f"Size:  {OUT.stat().st_size/1024:.1f} KB")
print(f"Rows:  {len(keys_sorted)}")
print(f"\nSummary:")
print(f"  QA1:  {dict(c1)}  total {sum(c1.values())}")
print(f"  QA2:  {dict(c2)}  total {sum(c2.values())}")
print(f"  PROD: {dict(cp)}  total {sum(cp.values())}")
