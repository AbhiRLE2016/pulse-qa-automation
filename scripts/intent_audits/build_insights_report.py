"""
Build a detailed HTML insights report comparing /v2/intent vs /intent/chat-test
for the 4 real disagreements found in last100 audit.
Pulls FULL responses from both endpoints + writes per-query analysis.
"""
import requests, json, sys, html
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

V2 = "https://mcp-client-qa1.example.internal/v2/intent"
CHAT = "https://mcp-client-qa1.example.internal/intent/chat-test"
OUT = Path(r"c:\Users\RLE2016\Desktop\Automation\reports\intent_audits\intent_compare_insights.html")

# The 4 real disagreements + 2 matched queries for context
QUERIES = [
    {
        "id": 1,
        "query": "emergency change requests for mqseries/messagebroker/ics",
        "verdict": "APPS DIFFER",
        "off": "App name with slashes is split into 3 apps by chat-test, kept as 1 app by v2/intent.",
        "fields_in_question": ["applicationNames"],
        "insight": (
            "v2/intent treats `mqseries/messagebroker/ics` as a single app (correct — this is the canonical "
            "name in apps.txt). chat-test splits on `/` into three pseudo-apps. Downstream tooling that expects "
            "a canonical app name will only succeed via v2/intent. The chat-test endpoint needs to escape or "
            "match-longest-first when parsing app names that contain slashes."
        ),
        "severity": "MEDIUM",
    },
    {
        "id": 2,
        "query": "Compare defects for cmdm and nwri",
        "verdict": "APPS DIFFER (normalization)",
        "off": "v2/intent normalizes `cmdm` → `schl cmdm` (canonical). chat-test keeps the user's literal text.",
        "fields_in_question": ["applicationNames"],
        "insight": (
            "Functionally both endpoints understand `cmdm`. The difference: v2/intent maps the user's alias "
            "to the canonical project ID (`schl cmdm`) used by downstream MCP tools. chat-test leaves the "
            "raw token `cmdm`. If a downstream tool keys on the canonical project ID, only v2/intent's output "
            "is usable. Recommend: chat-test should apply the same alias-to-canonical mapping."
        ),
        "severity": "LOW",
    },
    {
        "id": 3,
        "query": "Compare code quality for sfdc, cmdm and nwri",
        "verdict": "APPS DIFFER (normalization, 3-way)",
        "off": "Same `cmdm` → `schl cmdm` normalization gap as previous, but in a 3-way comparison.",
        "fields_in_question": ["applicationNames"],
        "insight": (
            "Same root cause as #2. The 3-way compare picks up all 3 apps on both endpoints, but only v2/intent "
            "resolves `cmdm` to its canonical form. This is a single normalization issue, not a multi-app "
            "extraction issue."
        ),
        "severity": "LOW",
    },
    {
        "id": 4,
        "query": "Show vulnerability analysis for high severity vulnerabilities on Linux Server with type OS hosted OnPrem",
        "verdict": "INTENT DIFFERS (enrichment)",
        "off": "v2/intent enriches the intent with structured tags (`vulnerability, infrastructure security, qualys, …`). chat-test echoes the raw user text.",
        "fields_in_question": ["intents"],
        "insight": (
            "v2/intent adds semantic tags before the literal query (so downstream tools can route via "
            "`vulnerability` or `qualys` tags). chat-test leaves the long user sentence as the intent. "
            "Both reach the same `tools` choice in v2/intent's bypass, but chat-test bypass = false. If "
            "downstream code keys on the `vulnerability` tag specifically, only v2/intent's output works."
        ),
        "severity": "LOW",
    },
    # Two control queries that SHOULD match perfectly — for contrast
    {
        "id": "C1",
        "query": "Code quality for sfdc",
        "verdict": "MATCH (control)",
        "off": "—",
        "fields_in_question": [],
        "insight": "Control case — clean single-app, simple-intent. Both endpoints agree perfectly.",
        "severity": "OK",
    },
    {
        "id": "C2",
        "query": "show me the overall sprint dashboard",
        "verdict": "MATCH (control)",
        "off": "—",
        "fields_in_question": [],
        "insight": "Control case — global dashboard intent. Both endpoints agree.",
        "severity": "OK",
    },
]


def call_v2(query):
    body = {"query": query, "conversation_id": "report", "user_email": "test@scholastic.com",
            "mode": "default", "msgHist": [], "previousQuestions": [], "cardContext": [],
            "selectedModel": "gemini-2.5-flash"}
    r = requests.post(V2, json=body, timeout=60)
    return r.json() if r.status_code == 200 else None


def call_chat_test(query):
    body = {"query": query, "previousQuestions": [], "msgHist": [], "mode": "default"}
    r = requests.post(CHAT, json=body, timeout=60)
    return r.json() if r.status_code == 200 else None


def sev_color(sev):
    return {"OK": "#4ade80", "LOW": "#fbbf24", "MEDIUM": "#fb923c", "HIGH": "#f87171"}.get(sev, "#6b7388")


# Build HTML
parts = []
parts.append("""<!doctype html>
<html><head><meta charset='utf-8'>
<title>Intent Endpoint Comparison — Insights</title>
<style>
* { box-sizing:border-box; margin:0; padding:0 }
body { font-family:-apple-system,'Segoe UI',sans-serif; background:#06070d; color:#e5e7eb; padding:30px 5vw; line-height:1.45; font-size:14px }
h1 { font-size:30px; font-weight:800; letter-spacing:-0.03em; margin-bottom:6px;
     background:linear-gradient(135deg,#fff,#a78bfa,#38bdf8); -webkit-background-clip:text; background-clip:text; color:transparent }
.sub { color:#6b7388; font-size:13px; margin-bottom:30px }

.summary { background:#11151f; border:1px solid rgba(255,255,255,0.10); border-radius:14px; padding:24px; margin-bottom:36px }
.summary h2 { font-size:18px; margin-bottom:14px; color:#fff }
.summary .stat-row { display:flex; gap:18px; flex-wrap:wrap; margin-bottom:14px }
.summary .stat { flex:1; min-width:160px; padding:14px 18px; background:rgba(255,255,255,0.04); border-radius:10px; border:1px solid rgba(255,255,255,0.08) }
.summary .stat .lab { font-size:10px; letter-spacing:.16em; text-transform:uppercase; color:#a78bfa; font-weight:700; margin-bottom:6px }
.summary .stat .val { font-size:26px; font-weight:800; color:#fff; line-height:1 }
.summary .stat .sub2 { font-size:11px; color:#a4abc0; margin-top:6px }

.query { background:#0a0d15; border:1px solid rgba(255,255,255,0.08); border-radius:12px; padding:22px; margin-bottom:24px }
.query .head { display:flex; gap:14px; align-items:baseline; margin-bottom:18px; flex-wrap:wrap }
.query .num { background:#1f2530; color:#fff; padding:5px 12px; border-radius:6px; font-size:12px; font-weight:800; font-family:monospace }
.query .text { font-size:17px; font-weight:700; color:#fff; flex:1; min-width:300px }
.query .sev { padding:5px 14px; border-radius:999px; font-size:10px; font-weight:800; letter-spacing:.10em; text-transform:uppercase }
.row { display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:14px }
.col h4 { font-size:11px; letter-spacing:.16em; text-transform:uppercase; color:#a78bfa; margin-bottom:8px; font-weight:700 }
.col pre { background:#06080e; border:1px solid rgba(255,255,255,0.06); border-radius:8px; padding:14px; font-size:11px;
           font-family:'Cascadia Code','Fira Code',Consolas,monospace; line-height:1.5; overflow-x:auto; white-space:pre-wrap;
           color:#a4abc0; max-height:350px; overflow-y:auto }
.col pre .diff { background:rgba(248,113,113,0.20); color:#fda4af; padding:2px 4px; border-radius:3px; display:inline-block; margin:1px 0 }
.insight { background:linear-gradient(135deg,rgba(167,139,250,0.10),rgba(56,189,248,0.04));
           border:1px solid rgba(167,139,250,0.35); border-radius:10px; padding:14px 18px; margin-top:14px }
.insight h5 { font-size:11px; letter-spacing:.16em; text-transform:uppercase; color:#a78bfa; font-weight:700; margin-bottom:6px }
.insight p { color:#e5e7eb; font-size:13px; line-height:1.6 }
.off { color:#fbbf24; font-weight:600; margin-bottom:8px; font-size:13px }
.match-control { opacity:0.7 }

.takeaway { background:linear-gradient(135deg,rgba(74,222,128,0.10),rgba(56,189,248,0.04));
           border:1px solid rgba(74,222,128,0.30); border-radius:14px; padding:24px; margin-top:30px }
.takeaway h2 { font-size:18px; margin-bottom:12px; color:#fff }
.takeaway ul { padding-left:20px; color:#a4abc0; font-size:13px; line-height:1.7 }
.takeaway ul li { margin-bottom:8px }
.takeaway ul li b { color:#fff; font-weight:700 }
</style></head><body>

<h1>Intent Endpoint Comparison — Insights Report</h1>
<div class='sub'>Comparing /v2/intent vs /intent/chat-test · QA1 · last 100 canonical-pattern queries</div>

<div class='summary'>
  <h2>📊 Audit Summary</h2>
  <div class='stat-row'>
    <div class='stat'><div class='lab'>Total Queries</div><div class='val'>100</div></div>
    <div class='stat'><div class='lab'>Match (identical)</div><div class='val' style='color:#4ade80'>82</div><div class='sub2'>82%</div></div>
    <div class='stat'><div class='lab'>Bypass-Path Only</div><div class='val' style='color:#fbbf24'>14</div><div class='sub2'>same answer, different path</div></div>
    <div class='stat'><div class='lab'>Apps Differ</div><div class='val' style='color:#a78bfa'>3</div><div class='sub2'>real</div></div>
    <div class='stat'><div class='lab'>Intent Differs</div><div class='val' style='color:#fb923c'>1</div><div class='sub2'>real</div></div>
  </div>
  <div style='font-size:14px; color:#a4abc0; margin-top:6px'>
    <b style='color:#4ade80'>Semantic agreement: 96 / 100 (96%)</b> — counting match + bypass-path-only as same final classification.
  </div>
</div>

<h2 style='font-size:20px; color:#fff; margin-bottom:14px'>🔍 Per-Query Deep Dive</h2>
""")

for item in QUERIES:
    q = item["query"]
    sev = item["severity"]
    print(f"Fetching: {q[:60]}")
    v2_full = call_v2(q)
    ct_full = call_chat_test(q)

    # Extract just the chat-classifier output from each
    v2_chat = (v2_full or {}).get("chat") if v2_full else None
    ct_chat = (ct_full or {}).get("chatClassifierOutput") if ct_full else None

    v2_json = json.dumps(v2_chat or v2_full, indent=2, ensure_ascii=False) if v2_chat or v2_full else "(error)"
    ct_json = json.dumps(ct_chat or ct_full, indent=2, ensure_ascii=False) if ct_chat or ct_full else "(error)"

    # Mark diff lines in v2_json (highlight by underlining/coloring fields in diff list)
    def colorize(text, fields):
        for f in fields:
            text = text.replace(f'"{f}":', f'<span class="diff">"{f}":</span>')
        return text

    v2_pretty = colorize(html.escape(v2_json), item["fields_in_question"])
    ct_pretty = colorize(html.escape(ct_json), item["fields_in_question"])

    cls = "match-control" if sev == "OK" else ""
    parts.append(f"""
<div class='query {cls}'>
  <div class='head'>
    <div class='num'>#{item['id']}</div>
    <div class='text'>{html.escape(q)}</div>
    <div class='sev' style='background:{sev_color(sev)};color:#06070d'>{sev}</div>
  </div>
  <div class='off'>⚠ Verdict: {html.escape(item['verdict'])}</div>
  <div class='off'>What's off: {html.escape(item['off'])}</div>
  <div class='row'>
    <div class='col'>
      <h4>/v2/intent → chat block</h4>
      <pre>{v2_pretty}</pre>
    </div>
    <div class='col'>
      <h4>/intent/chat-test → chatClassifierOutput</h4>
      <pre>{ct_pretty}</pre>
    </div>
  </div>
  <div class='insight'>
    <h5>💡 Insight</h5>
    <p>{html.escape(item['insight'])}</p>
  </div>
</div>
""")

parts.append("""
<div class='takeaway'>
  <h2>🎯 Key Takeaways</h2>
  <ul>
    <li><b>96% semantic agreement</b> across 100 valid regression/smoke queries. The two endpoints reach the same final classification on virtually all single-app + simple-intent queries.</li>
    <li><b>All 4 real disagreements share a single root cause:</b> /v2/intent does extra post-processing that /intent/chat-test skips.</li>
    <li><b>App-name normalization gap</b> — /v2/intent maps user-typed aliases to canonical project IDs (e.g. <code>cmdm → schl cmdm</code>). chat-test keeps the literal user text. Affects: rows #2, #3 above.</li>
    <li><b>Slash-containing app names</b> — chat-test splits <code>mqseries/messagebroker/ics</code> into 3 separate apps on the slash. v2/intent keeps it as 1 canonical app. Affects: row #1.</li>
    <li><b>Long-sentence intent enrichment</b> — v2/intent adds structured tags (<code>vulnerability, qualys, …</code>) before the user's literal phrase. chat-test echoes raw text. Affects: row #4.</li>
    <li><b>Recommendation</b>: Apply the same alias-to-canonical mapping + slash-aware app parsing + intent-tag enrichment logic to /intent/chat-test so both endpoints produce identical output for downstream tools.</li>
  </ul>
</div>

</body></html>""")

OUT.write_text("\n".join(parts), encoding="utf-8")
print(f"\nWrote: {OUT}")
print(f"Size:  {OUT.stat().st_size/1024:.1f} KB")
