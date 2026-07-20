"""
Build a 3-env smoke comparison HTML report for 11-06-2026.
Shows all 40 queries × QA1/QA2/PROD side-by-side with colored statuses + diff flag.
"""
import openpyxl, html, sys, os
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DATE = "11-06-2026"
BASE = Path(r"c:\Users\RLE2016\Desktop\Automation\Automation_Prototype\smoke_test\reports")
OUT  = BASE / f"3env_comparison_{DATE}.html"


def load_env(env):
    p = BASE / env / DATE / "Validation_Report.xlsx"
    if not p.exists(): return {}
    wb = openpyxl.load_workbook(p)
    ws = wb.active
    rows = {}
    for r in range(2, ws.max_row + 1):
        qid = ws.cell(row=r, column=2).value
        bucket = ws.cell(row=r, column=3).value or ""
        query = ws.cell(row=r, column=4).value or ""
        status = ws.cell(row=r, column=6).value or ""
        if qid is not None:
            rows[(bucket, query)] = (qid, status)
    return rows


qa1 = load_env("qa1")
qa2 = load_env("qa2")
prod = load_env("prod")

all_keys = set(qa1) | set(qa2) | set(prod)
sorted_keys = sorted(all_keys, key=lambda k: (k[0], k[1]))


def status_class(s):
    s = (s or "").lower()
    if s == "pass": return "pass"
    if s == "defect": return "defect"
    if s == "warning": return "warning"
    if s == "error": return "error"
    return "unknown"


def color(s):
    return {"pass": "#4ade80", "defect": "#f87171", "warning": "#fbbf24", "error": "#9ca3af", "unknown": "#6b7388"}.get(status_class(s), "#6b7388")


# Compute stats
total = len(sorted_keys)
all_same = 0
two_same = 0
all_diff = 0
per_env_counts = {"qa1": {}, "qa2": {}, "prod": {}}
for k in sorted_keys:
    s1 = (qa1.get(k) or ("", ""))[1]
    s2 = (qa2.get(k) or ("", ""))[1]
    sp = (prod.get(k) or ("", ""))[1]
    for env, s in [("qa1", s1), ("qa2", s2), ("prod", sp)]:
        per_env_counts[env][s] = per_env_counts[env].get(s, 0) + 1
    unique = set([s1, s2, sp])
    if len(unique) == 1: all_same += 1
    elif len(unique) == 2: two_same += 1
    else: all_diff += 1

def stat_html(env, counts):
    parts = []
    for s in ["Pass", "Defect", "Warning", "Error"]:
        n = counts.get(s, 0)
        parts.append(f'<span style="color:{color(s)};font-weight:700">{s}: {n}</span>')
    return " · ".join(parts)


# Build HTML
parts = [f"""<!doctype html>
<html><head><meta charset='utf-8'><title>Smoke Test — 3-env Comparison · {DATE}</title>
<style>
* {{ box-sizing:border-box; margin:0; padding:0 }}
body {{ font-family:-apple-system,'Segoe UI',sans-serif; background:#06070d; color:#e5e7eb; padding:24px 5vw; font-size:13px; line-height:1.45 }}
h1 {{ font-size:26px; font-weight:800; letter-spacing:-0.02em; margin-bottom:6px;
     background:linear-gradient(135deg,#fff,#a78bfa,#38bdf8); -webkit-background-clip:text; background-clip:text; color:transparent }}
.sub {{ color:#6b7388; font-size:13px; margin-bottom:24px }}

.summary {{ display:flex; gap:14px; flex-wrap:wrap; margin-bottom:18px }}
.card {{ background:#11151f; border:1px solid rgba(255,255,255,0.08); border-radius:10px; padding:14px 18px; min-width:200px }}
.card .env {{ font-size:11px; letter-spacing:.16em; text-transform:uppercase; color:#a78bfa; font-weight:700; margin-bottom:6px }}
.card .total {{ font-size:22px; font-weight:800; color:#fff; margin-bottom:6px }}
.card .breakdown {{ font-size:11px; color:#a4abc0 }}

.agreement {{ background:linear-gradient(135deg,rgba(167,139,250,0.10),rgba(56,189,248,0.04));
              border:1px solid rgba(167,139,250,0.30); border-radius:10px; padding:16px 22px; margin-bottom:24px }}
.agreement h3 {{ font-size:14px; color:#fff; margin-bottom:8px }}
.agreement .row {{ display:flex; gap:24px; font-size:13px; color:#a4abc0 }}
.agreement b {{ color:#fff }}

table {{ width:100%; border-collapse:separate; border-spacing:0; background:#0a0d15; border:1px solid rgba(255,255,255,0.06); border-radius:8px; overflow:hidden }}
th {{ background:#1f2530; color:#fff; padding:10px; font-size:11px; font-weight:700; letter-spacing:.10em; text-transform:uppercase; text-align:left; position:sticky; top:0 }}
td {{ padding:8px 12px; border-bottom:1px solid rgba(255,255,255,0.04); vertical-align:top }}
.bucket {{ color:#a78bfa; font-weight:700; font-size:10px; letter-spacing:.10em; text-transform:uppercase }}
.qtxt {{ color:#e5e7eb; font-size:12.5px }}
.status {{ font-weight:700; font-size:11px; letter-spacing:.04em; padding:3px 8px; border-radius:6px; display:inline-block }}
.status.pass {{ background:rgba(74,222,128,0.10); color:#4ade80; border:1px solid rgba(74,222,128,0.30) }}
.status.defect {{ background:rgba(248,113,113,0.10); color:#f87171; border:1px solid rgba(248,113,113,0.30) }}
.status.warning {{ background:rgba(251,191,36,0.10); color:#fbbf24; border:1px solid rgba(251,191,36,0.30) }}
.status.error {{ background:rgba(156,163,175,0.10); color:#9ca3af; border:1px solid rgba(156,163,175,0.30) }}
.status.unknown {{ background:rgba(107,115,136,0.10); color:#6b7388; border:1px solid rgba(107,115,136,0.30) }}
.match-yes {{ color:#4ade80; font-weight:700; font-size:11px }}
.match-no  {{ color:#fb923c; font-weight:700; font-size:11px }}
tr.diff {{ background:rgba(251,146,60,0.04) }}
</style></head><body>

<h1>📊 Smoke Test — 3-env Comparison</h1>
<div class='sub'>Date: {DATE} · {total} queries · QA1 / QA2 / PROD</div>

<div class='summary'>
  <div class='card'><div class='env'>QA1</div><div class='total'>40 queries</div><div class='breakdown'>{stat_html('qa1', per_env_counts['qa1'])}</div></div>
  <div class='card'><div class='env'>QA2</div><div class='total'>40 queries</div><div class='breakdown'>{stat_html('qa2', per_env_counts['qa2'])}</div></div>
  <div class='card'><div class='env'>PROD</div><div class='total'>40 queries</div><div class='breakdown'>{stat_html('prod', per_env_counts['prod'])}</div></div>
</div>

<div class='agreement'>
  <h3>🤝 Cross-env Agreement</h3>
  <div class='row'>
    <div><b style='color:#4ade80'>{all_same}</b> queries · all 3 envs agree ({100*all_same/total:.0f}%)</div>
    <div><b style='color:#fbbf24'>{two_same}</b> queries · 2 envs agree, 1 differs</div>
    <div><b style='color:#f87171'>{all_diff}</b> queries · all 3 envs differ</div>
  </div>
</div>

<table>
<thead><tr>
  <th>#</th><th>Bucket</th><th>Query</th><th>QA1</th><th>QA2</th><th>PROD</th><th>Match?</th>
</tr></thead>
<tbody>
"""]

for i, key in enumerate(sorted_keys, start=1):
    bucket, query = key
    s_qa1 = (qa1.get(key) or ("", ""))[1]
    s_qa2 = (qa2.get(key) or ("", ""))[1]
    s_prod = (prod.get(key) or ("", ""))[1]
    unique = set([s_qa1, s_qa2, s_prod])
    match = len(unique) == 1
    row_cls = "" if match else "diff"
    match_label = '<span class="match-yes">✓</span>' if match else '<span class="match-no">✗</span>'
    parts.append(f"""<tr class='{row_cls}'>
  <td>{i}</td>
  <td><span class='bucket'>{html.escape(bucket)}</span></td>
  <td class='qtxt'>{html.escape(query)}</td>
  <td><span class='status {status_class(s_qa1)}'>{html.escape(s_qa1)}</span></td>
  <td><span class='status {status_class(s_qa2)}'>{html.escape(s_qa2)}</span></td>
  <td><span class='status {status_class(s_prod)}'>{html.escape(s_prod)}</span></td>
  <td>{match_label}</td>
</tr>""")

parts.append("</tbody></table></body></html>")

OUT.write_text("\n".join(parts), encoding="utf-8")
print(f"Wrote: {OUT}")
print(f"Size:  {OUT.stat().st_size/1024:.1f} KB")
print(f"Rows:  {len(sorted_keys)}")
