"""
Final 2-way report — only the 2 cmdm-normalization queries.
Compares /v2/intent vs /intent/test.
"""
import requests, json, sys, html
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

V2  = "https://mcp-client-qa1.example.internal/v2/intent"
RAW = "https://mcp-client-qa1.example.internal/intent/test"
OUT = Path(r"c:\Users\RLE2016\Desktop\Automation\reports\intent_audits\intent_normalization_insights.html")

QUERIES = [
    {
        "id": 1,
        "query": "Compare defects for cmdm and nwri",
        "verdict": "APPS DIFFER (normalization)",
        "off": "v2/intent → `schl cmdm`. intent/test raw → `CMDM`, then fuzzy → `schl cmdm`.",
        "fields_in_question": ["applicationNames", "projectNames", "fuzzyMatchedProjects"],
        "insight": (
            "intent/test reveals the LLM extracts the user's literal text (CMDM). The fuzzy-match layer "
            "maps it to `schl cmdm` (the canonical project ID in apps.txt). v2/intent honors that "
            "fuzzy match in its final classification. Both endpoints are pipeline-consistent here — "
            "v2/intent just surfaces the normalized form to downstream MCP tools."
        ),
        "severity": "LOW",
    },
    {
        "id": 2,
        "query": "Compare code quality for sfdc, cmdm and nwri",
        "verdict": "APPS DIFFER (normalization, 3-way)",
        "off": "Same cmdm→schl cmdm normalization, in a 3-way compare context.",
        "fields_in_question": ["applicationNames", "projectNames", "fuzzyMatchedProjects"],
        "insight": (
            "Same root cause as #1 — the fuzzy-match canonicalization. intent/test raw extracts all 3 "
            "apps (sfdc, cmdm, nwri); the fuzzy pipeline correctly resolves cmdm to schl cmdm. "
            "v2/intent applies that normalization for downstream consistency."
        ),
        "severity": "LOW",
    },
    {
        "id": 3,
        "query": "show me the overall sprint dashboard",
        "verdict": "MATCH (global dashboard control)",
        "off": "—",
        "fields_in_question": ["dashboardType", "metricCategory", "intents"],
        "insight": (
            "Global-dashboard query — no specific app. v2/intent classifies it as a sprint dashboard intent. "
            "intent/test's raw extractor returns no project names (correct — there isn't one) and the "
            "metric category. Both endpoints align: this is a global/no-project query routed to the sprint "
            "dashboard. Good control case showing that non-app queries are handled cleanly by both endpoints."
        ),
        "severity": "OK",
    },
]


def call(url, body):
    try:
        r = requests.post(url, json=body, timeout=60)
        return r.json() if r.status_code == 200 else {"error": f"HTTP {r.status_code}", "body": r.text[:300]}
    except Exception as e:
        return {"error": str(e)}


def call_v2(q):
    return call(V2, {"query": q, "conversation_id": "report", "user_email": "test@scholastic.com",
                     "mode": "default", "msgHist": [], "previousQuestions": [], "cardContext": [],
                     "selectedModel": "gemini-2.5-flash"})


def call_raw(q):
    return call(RAW, {"query": q, "previousQuestions": []})


def sev_color(s):
    return {"OK": "#4ade80", "LOW": "#fbbf24", "MEDIUM": "#fb923c", "HIGH": "#f87171"}.get(s, "#6b7388")


def colorize(text, fields):
    for f in fields:
        text = text.replace(f'"{f}":', f'<span class="diff">"{f}":</span>')
    return text


parts = []
parts.append("""<!doctype html>
<html><head><meta charset='utf-8'>
<title>Intent — Normalization Insights</title>
<style>
* { box-sizing:border-box; margin:0; padding:0 }
body { font-family:-apple-system,'Segoe UI',sans-serif; background:#06070d; color:#e5e7eb; padding:30px 5vw; line-height:1.45; font-size:14px }
h1 { font-size:30px; font-weight:800; letter-spacing:-0.03em; margin-bottom:6px;
     background:linear-gradient(135deg,#fff,#a78bfa,#38bdf8); -webkit-background-clip:text; background-clip:text; color:transparent }
.sub { color:#6b7388; font-size:13px; margin-bottom:30px }
.summary { background:#11151f; border:1px solid rgba(255,255,255,0.10); border-radius:14px; padding:24px; margin-bottom:36px }
.summary h2 { font-size:18px; margin-bottom:14px; color:#fff }
.summary p { color:#a4abc0; font-size:13px; line-height:1.7 }
.summary p b { color:#fff }
.summary code { background:rgba(255,255,255,0.06); padding:2px 6px; border-radius:4px; color:#7dd3fc; font-size:12px }

.query { background:#0a0d15; border:1px solid rgba(255,255,255,0.08); border-radius:12px; padding:22px; margin-bottom:24px }
.query .head { display:flex; gap:14px; align-items:baseline; margin-bottom:18px; flex-wrap:wrap }
.query .num { background:#1f2530; color:#fff; padding:5px 12px; border-radius:6px; font-size:12px; font-weight:800; font-family:monospace }
.query .text { font-size:17px; font-weight:700; color:#fff; flex:1; min-width:300px }
.query .sev { padding:5px 14px; border-radius:999px; font-size:10px; font-weight:800; letter-spacing:.10em; text-transform:uppercase }
.row { display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:14px }
@media (max-width:900px) { .row { grid-template-columns:1fr } }
.col h4 { font-size:11px; letter-spacing:.16em; text-transform:uppercase; color:#a78bfa; margin-bottom:8px; font-weight:700 }
.col .endpoint { color:#7dd3fc; font-family:monospace; font-size:11px; margin-bottom:4px }
.col pre { background:#06080e; border:1px solid rgba(255,255,255,0.06); border-radius:8px; padding:14px; font-size:11px;
           font-family:'Cascadia Code','Fira Code',Consolas,monospace; line-height:1.5; overflow-x:auto; white-space:pre-wrap;
           color:#a4abc0; max-height:420px; overflow-y:auto }
.col pre .diff { background:rgba(248,113,113,0.20); color:#fda4af; padding:2px 4px; border-radius:3px; display:inline-block; margin:1px 0 }
.insight { background:linear-gradient(135deg,rgba(167,139,250,0.10),rgba(56,189,248,0.04));
           border:1px solid rgba(167,139,250,0.35); border-radius:10px; padding:14px 18px; margin-top:14px }
.insight h5 { font-size:11px; letter-spacing:.16em; text-transform:uppercase; color:#a78bfa; font-weight:700; margin-bottom:6px }
.insight p { color:#e5e7eb; font-size:13px; line-height:1.6 }
.off { color:#fbbf24; font-weight:600; margin-bottom:8px; font-size:13px }
.takeaway { background:linear-gradient(135deg,rgba(74,222,128,0.10),rgba(56,189,248,0.04));
           border:1px solid rgba(74,222,128,0.30); border-radius:14px; padding:24px; margin-top:30px }
.takeaway h2 { font-size:18px; margin-bottom:12px; color:#fff }
.takeaway ul { padding-left:20px; color:#a4abc0; font-size:13px; line-height:1.7 }
.takeaway ul li { margin-bottom:8px }
.takeaway ul li b { color:#fff; font-weight:700 }
.takeaway code { background:rgba(255,255,255,0.06); padding:2px 6px; border-radius:4px; color:#7dd3fc; font-size:12px }
</style></head><body>

<h1>Intent — Normalization Insights</h1>
<div class='sub'>Compare queries on cmdm · /v2/intent vs /intent/test</div>

<div class='summary'>
  <h2>📌 Focus of this report</h2>
  <p>These 2 queries illustrate how <code>cmdm</code> (user alias) is resolved to <code>schl cmdm</code> (canonical project ID) through the fuzzy-match layer.</p>
  <ul style='margin:10px 0 0 22px; color:#a4abc0; font-size:13px; line-height:1.8'>
    <li><code>/v2/intent</code> → the production classifier (chat block — post-processed: fuzzy-matched + enriched)</li>
    <li><code>/intent/test</code> → the raw LLM extractor + fuzzy-match layer (debug endpoint)</li>
  </ul>
  <p style='margin-top:10px'><b style='color:#4ade80'>Key finding:</b> The raw extractor extracts <code>cmdm</code> as-is, then the fuzzy-match layer correctly resolves it to <code>schl cmdm</code>. v2/intent's final classification honors that resolution.</p>
</div>
""")

for item in QUERIES:
    q = item["query"]
    sev = item["severity"]
    print(f"Fetching for: {q[:60]}")
    v2 = call_v2(q)
    raw = call_raw(q)

    v2_chat = (v2 or {}).get("chat", v2)
    v2_json = json.dumps(v2_chat, indent=2, ensure_ascii=False) if v2_chat else "(error)"
    raw_json = json.dumps(raw, indent=2, ensure_ascii=False) if raw else "(error)"

    fields = item["fields_in_question"]
    v2_pretty = colorize(html.escape(v2_json), fields)
    raw_pretty = colorize(html.escape(raw_json), fields)

    parts.append(f"""
<div class='query'>
  <div class='head'>
    <div class='num'>#{item['id']}</div>
    <div class='text'>{html.escape(q)}</div>
    <div class='sev' style='background:{sev_color(sev)};color:#06070d'>{sev}</div>
  </div>
  <div class='off'>⚠ Verdict: {html.escape(item['verdict'])}</div>
  <div class='off'>What's off: {html.escape(item['off'])}</div>
  <div class='row'>
    <div class='col'>
      <h4>1. v2/intent (production)</h4>
      <div class='endpoint'>POST /v2/intent → .chat</div>
      <pre>{v2_pretty}</pre>
    </div>
    <div class='col'>
      <h4>2. intent/test (raw extractor)</h4>
      <div class='endpoint'>POST /intent/test (full response)</div>
      <pre>{raw_pretty}</pre>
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
  <h2>🎯 Takeaways</h2>
  <ul>
    <li><b>The cmdm alias is the only normalization case</b> highlighted across these queries.</li>
    <li><b>Pipeline behavior:</b> raw LLM extracts <code>cmdm</code> as-is → fuzzy-match layer maps it to <code>schl cmdm</code> → <code>/v2/intent</code> uses the normalized name in its final classification.</li>
    <li><b>Both endpoints agree at the signal level.</b> The diff is purely cosmetic — v2/intent surfaces the canonical name, intent/test exposes both the raw extraction and the fuzzy suggestion.</li>
    <li><b>Multi-app compares (2-way and 3-way) both work correctly.</b> All apps are picked up in both endpoints; only the form (alias vs canonical) differs.</li>
  </ul>
</div>

</body></html>""")

OUT.write_text("\n".join(parts), encoding="utf-8")
print(f"\nWrote: {OUT}")
print(f"Size:  {OUT.stat().st_size/1024:.1f} KB")
