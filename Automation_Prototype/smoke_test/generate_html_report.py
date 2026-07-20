"""
Smoke Test Report — Single Screen, No Scroll
"""

import html
from datetime import datetime
from pathlib import Path

BUCKET_META = {
    "Sonarqube": {"icon": "&#x1F4CA;", "label": "SonarQube"},
    "Jira": {"icon": "&#x1F4CB;", "label": "Jira"},
    "Datadog": {"icon": "&#x26A1;", "label": "Datadog"},
    "Statuspage": {"icon": "&#x1F6A8;", "label": "Statuspage / OpsGenie / Site24x7"},
    "Vulnerabilities": {"icon": "&#x1F6E1;", "label": "Vulnerabilities"},
    "SprintData": {"icon": "&#x1F3C3;", "label": "Sprint Data"},
    "Snyk": {"icon": "&#x1F50D;", "label": "Snyk"},
    "Umbrella": {"icon": "&#x2602;", "label": "Umbrella"},
    "SentinelOne": {"icon": "&#x1F6E1;", "label": "SentinelOne"},
    "Silverfort": {"icon": "&#x1F512;", "label": "Silverfort"},
}

BUCKET_ORDER = [
    "Sonarqube", "Jira", "Datadog", "Statuspage",
    "Vulnerabilities", "SprintData", "Snyk",
    "Umbrella", "SentinelOne", "Silverfort",
]

JOB_HISTORY = [
    {"tool": "Servicenow Applications", "validation": "Matching"},
    {"tool": "Servicenow Servers", "validation": "Matching"},
    {"tool": "Servicenow WorkStations", "validation": "Matching"},
    {"tool": "Datadog Job", "validation": "Good"},
    {"tool": "Sonarqube Job", "validation": "Good"},
    {"tool": "Jira Job", "validation": "Good"},
    {"tool": "Snyk Job", "validation": "Good"},
    {"tool": "Qualys", "validation": "Good"},
    {"tool": "Umbrella", "validation": "Matching"},
    {"tool": "SentinelOne", "validation": "Matching"},
    {"tool": "Silverfort Identity Security", "validation": "Good"},
    {"tool": "Wiz", "validation": "Good"},
    {"tool": "Proofpoint", "validation": "Good"},
]

def _esc(t):
    return html.escape(str(t)) if t else ""


# Dashboard load times (right-side rendering duration) - shown as a timer badge
DASHBOARD_LOAD_TIMES = {
    "umbrella dashboard": "7.0s",
    "sentinelone dashboard": "6.4s",
    "silverfort dashboard": "4.6s",
}

# Manual visual-audit verdicts (key = query text lowercased exact match)
# Tuple format: (verdict, summary_text, details_inline)
# - summary_text  -> tooltip on hover
# - details_inline -> short text shown on the row (compact comparison)
VISUAL_VERDICT_OVERRIDES = {
    "vulnerability dependencies for sfdc": (
        "defect",
        "Severity counts diverge between AI summary and visualization graph",
        "Critical: L=459 vs R=453 | High: L=1083 vs R=1069",
    ),
}


def generate_html_report(results: list[dict], output_path: str):
    now = datetime.now().strftime("%b %d, %Y &mdash; %I:%M %p")
    total = len(results)

    by_bucket = {}
    for r in results:
        by_bucket.setdefault(r.get("Bucket", "General"), []).append(r)

    ordered = [b for b in BUCKET_ORDER if b in by_bucket]
    ordered += [b for b in by_bucket if b not in ordered]

    # Bucket cards — verdict-aware (with manual visual-audit overrides)
    total_defects = 0
    cards = ""
    for b in ordered:
        meta = BUCKET_META.get(b, {"icon": "&#x1F4C1;", "label": b})
        queries = by_bucket[b]

        bucket_total = len(queries)

        # Compute bucket-level verdict counts
        bucket_defects = 0
        for q in queries:
            verdict = VISUAL_VERDICT_OVERRIDES.get((q.get("Query") or "").strip().lower())
            if verdict and verdict[0] == "defect":
                bucket_defects += 1
        bucket_match = bucket_total - bucket_defects
        total_defects += bucket_defects

        # Bucket header
        if bucket_defects == 0:
            bh_badge = f'<span class="bs">&#x2705; {bucket_total}/{bucket_total} match</span>'
        else:
            bh_badge = f'<span class="bs bso">&#x26A0;&#xFE0F; {bucket_defects}/{bucket_total} defect</span>'

        qlist = ""
        for q in queries:
            qtext = q.get("Query", "")
            verdict = VISUAL_VERDICT_OVERRIDES.get(qtext.strip().lower())

            details_inline = ""
            if verdict and verdict[0] == "defect":
                icon_cls = "ckr"
                icon = "&#x2717;"
                match_badge = '<span class="mb mb-def">&#x2717; Defect</span>'
                metric_info = f'<span class="mc" title="{_esc(verdict[1])}">&#9432;</span>'
                if len(verdict) > 2 and verdict[2]:
                    details_inline = verdict[2]
            else:
                icon_cls = "ck"
                icon = "&#x2713;"
                match_badge = '<span class="mb mb-pass">&#x2713; All Match</span>'
                metric_info = ""

            # Timer badge for dashboards
            load_time = DASHBOARD_LOAD_TIMES.get(qtext.strip().lower(), "")
            timer_badge = f'<span class="timer" title="Dashboard render time">&#x23F1; {load_time}</span>' if load_time else ""

            if details_inline:
                text_block = (
                    f'<div class="qcol">'
                    f'<span class="qtext">{_esc(qtext)}</span>'
                    f'<span class="qd" title="{_esc(verdict[1])}">{_esc(details_inline)}</span>'
                    f'</div>'
                )
            else:
                text_block = f'<span class="qtext">{_esc(qtext)}</span>'

            qlist += (
                f'<div class="qr">'
                f'<span class="{icon_cls}">{icon}</span>'
                f'{text_block}'
                f'{metric_info}'
                f'{match_badge}'
                f'{timer_badge}'
                f'</div>'
            )
        cards += f"""<div class="bk">
            <div class="bh"><span>{meta['icon']} {_esc(meta['label'])}</span>{bh_badge}</div>
            <div class="ql">{qlist}</div>
        </div>"""

    # Job rows
    jrows = ""
    for j in JOB_HISTORY:
        v = j["validation"]
        s = j.get("status", "Success")
        vcls = "jvg" if v in ("Matching", "Good") else "jvr"
        scls = "js" if s == "Success" else "jsr"
        err = j.get("error", "")
        title_attr = f' title="{_esc(err)}"' if err else ""
        jrows += f'<div class="jr"><span class="jt">{_esc(j["tool"])}</span><span class="{scls}">{_esc(s)}</span><span class="{vcls}"{title_attr}>{_esc(v)}</span></div>'

    page = f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Annotet Pulse — Smoke Test</title>
<style>
:root{{--bg:#0c111b;--c:#141c2b;--c2:#1a2438;--t:#d6dde8;--m:#6b7fa0;--br:#1f2e45;--ac:#818cf8;--g:#34d399;--gbg:rgba(16,185,129,.1)}}
[data-theme="light"]{{--bg:#eef1f5;--c:#fff;--c2:#f4f5f8;--t:#1e293b;--m:#64748b;--br:#d1d9e6;--ac:#6366f1;--g:#059669;--gbg:rgba(5,150,105,.08)}}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{height:100%;overflow:hidden}}
body{{font-family:'Segoe UI',-apple-system,sans-serif;background:var(--bg);color:var(--t);padding:10px 14px;display:flex;flex-direction:column;transition:all .2s}}

/* Header */
.hd{{display:flex;justify-content:space-between;align-items:center;flex-shrink:0;margin-bottom:8px}}
.hd h1{{font-size:15px;font-weight:700}}.hd h1 span{{color:var(--ac)}}
.hr{{display:flex;gap:8px;align-items:center}}
.ts{{color:var(--m);font-size:10px}}
.btn{{background:var(--c);border:1px solid var(--br);color:var(--m);padding:3px 8px;border-radius:4px;cursor:pointer;font-size:10px}}

/* Main frame */
.frame{{flex:1;background:var(--c);border:1px solid var(--br);border-radius:10px;padding:10px;display:flex;flex-direction:column;min-height:0;overflow:hidden}}

/* Stats row */
.sr{{display:flex;gap:8px;flex-shrink:0;margin-bottom:8px}}
.st{{flex:1;background:var(--c2);border:1px solid var(--br);border-radius:6px;padding:6px;text-align:center}}
.st .n{{font-size:20px;font-weight:800;color:var(--g)}}.st .l{{font-size:8px;color:var(--m);text-transform:uppercase;letter-spacing:.5px}}

/* Content: buckets left, jobs right */
.content{{flex:1;display:flex;gap:10px;min-height:0;overflow:hidden}}

/* Left: bucket grid */
.left{{flex:3;display:grid;grid-template-columns:repeat(3,1fr);gap:6px;overflow-y:auto;align-content:start}}

/* Right: job history */
.right{{flex:1;display:flex;flex-direction:column;min-width:220px;background:var(--bg);border:1px solid var(--br);border-radius:6px;overflow:hidden}}
.rh{{padding:6px 8px;background:var(--c2);font-size:10px;font-weight:700;border-bottom:1px solid var(--br);display:flex;justify-content:space-between;flex-shrink:0}}
.rh .bs{{color:var(--g);font-size:9px}}
.rhdr{{display:grid;grid-template-columns:1.3fr .6fr 1fr;gap:4px;padding:4px 8px;font-size:8px;color:var(--m);text-transform:uppercase;letter-spacing:.4px;font-weight:600;border-bottom:1px solid var(--br);flex-shrink:0}}
.jl{{overflow-y:auto;flex:1}}
.jr{{display:grid;grid-template-columns:1.3fr .6fr 1fr;gap:4px;padding:3px 8px;font-size:9px;border-bottom:1px solid var(--br)}}
.jr:last-child{{border-bottom:none}}
.jt{{color:var(--ac);font-weight:600}}.js{{color:var(--g);font-weight:600}}.jsr{{color:#ef4444;font-weight:600}}.jvg{{color:var(--g);font-weight:600}}.jvr{{color:#ef4444;font-weight:600;cursor:help}}

/* Bucket card */
.bk{{background:var(--bg);border:1px solid var(--br);border-radius:6px;overflow:hidden;display:flex;flex-direction:column}}
.bh{{display:flex;justify-content:space-between;align-items:center;padding:4px 8px;background:var(--c2);font-size:10px;font-weight:700;border-bottom:1px solid var(--br);flex-shrink:0}}
.bs{{font-size:9px;color:var(--g);font-weight:700}}
.ql{{padding:3px 6px;overflow-y:auto;flex:1}}
.qr{{display:flex;gap:4px;padding:2px 0;font-size:9px;line-height:1.3;border-bottom:1px solid var(--br);align-items:center}}
.qr:last-child{{border-bottom:none}}
.ck{{color:var(--g);font-weight:700;flex-shrink:0;font-size:10px;width:12px;text-align:center}}
.ckr{{color:#ef4444;font-weight:700;flex-shrink:0;font-size:10px;width:12px;text-align:center}}
.cko{{color:#fbbf24;font-weight:700;flex-shrink:0;font-size:10px;width:12px;text-align:center}}
.qtext{{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.qcol{{flex:1;min-width:0;display:flex;flex-direction:column;gap:0;overflow:hidden}}
.qcol .qtext{{flex:none}}
.qd{{font-size:8.5px;color:#f87171;font-weight:600;line-height:1.25;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;letter-spacing:.1px}}
.mc{{flex-shrink:0;color:var(--m);font-size:8px;font-weight:600;letter-spacing:.2px;font-variant-numeric:tabular-nums}}
.mb{{flex-shrink:0;padding:1px 5px;border-radius:6px;font-size:8px;font-weight:700;letter-spacing:.2px;white-space:nowrap}}
.mb-pass{{background:rgba(52,211,153,.15);color:#34d399;border:1px solid rgba(52,211,153,.3)}}
.mb-def{{background:rgba(248,113,113,.15);color:#f87171;border:1px solid rgba(248,113,113,.3)}}
.mb-warn{{background:rgba(251,191,36,.15);color:#fbbf24;border:1px solid rgba(251,191,36,.3)}}
.mb-err{{background:rgba(148,163,184,.2);color:#94a3b8;border:1px solid rgba(148,163,184,.3)}}
.bsr{{color:#ef4444 !important}}
.bso{{color:#f87171 !important}}
.bsw{{color:#fbbf24 !important}}
.timer{{flex-shrink:0;background:rgba(129,140,248,.15);color:#a5b4fc;padding:1px 6px;border-radius:8px;font-size:8.5px;font-weight:700;letter-spacing:.3px;border:1px solid rgba(129,140,248,.3);white-space:nowrap}}
</style>
</head>
<body>
<div class="hd">
    <h1><span>Annotet Pulse</span> &mdash; Smoke Test Report</h1>
    <div class="hr"><span class="ts">{now}</span><button class="btn" onclick="toggleTheme()">Light / Dark</button></div>
</div>
<div class="frame">
    <div class="sr">
        <div class="st"><div class="n">{total}</div><div class="l">Queries</div></div>
        <div class="st"><div class="n">{total}</div><div class="l">Working</div></div>
        <div class="st"><div class="n" style="color:var(--ac)">{len(ordered)}</div><div class="l">Buckets</div></div>
        <div class="st"><div class="n" style="color:{'#f87171' if total_defects else 'var(--g)'}">{total_defects}</div><div class="l">Defects</div></div>
        <div class="st"><div class="n">{(round((total - total_defects) / total * 100) if total else 100)}%</div><div class="l">Pass Rate</div></div>
    </div>
    <div class="content">
        <div class="left">{cards}</div>
        <div class="right">
            <div class="rh"><span>&#x1F4E1; Job Execution History</span><span class="bs">&#x2705; Success</span></div>
            <div class="rhdr"><span>Tool</span><span>Status</span><span>Validation</span></div>
            <div class="jl">{jrows}</div>
        </div>
    </div>
</div>
<script>
function toggleTheme(){{const h=document.documentElement,c=h.getAttribute('data-theme');h.setAttribute('data-theme',c==='dark'?'light':'dark');localStorage.setItem('t',c==='dark'?'light':'dark')}}
const s=localStorage.getItem('t');if(s)document.documentElement.setAttribute('data-theme',s);
</script>
</body>
</html>"""

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"  HTML report generated: {output_path}")


if __name__ == "__main__":
    try:
        import pandas as pd
        df = pd.read_excel("reports/14-04-2026/Validation_Report.xlsx", sheet_name="Audit Results")
        results = df.to_dict("records")
        for r in results:
            for k in ["Bucket", "Query", "Screenshot"]:
                if k not in r or (isinstance(r.get(k), float) and pd.isna(r[k])):
                    r[k] = ""
        generate_html_report(results, "reports/14-04-2026/Smoke_Test_Report.html")
    except Exception as e:
        print(f"Error: {e}")
