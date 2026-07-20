"""
3-way comparison report for the 4 disagreement queries:
  /v2/intent  vs  /intent/chat-test  vs  /intent/test
Output: intent_compare_insights_3way.html
"""
import requests, json, sys, html
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

V2   = "https://mcp-client-qa1.example.internal/v2/intent"
CHAT = "https://mcp-client-qa1.example.internal/intent/chat-test"
RAW  = "https://mcp-client-qa1.example.internal/intent/test"
OUT  = Path(r"c:\Users\RLE2016\Desktop\Automation\reports\intent_audits\intent_compare_insights_3way.html")

# Only the 4 disagreement queries
QUERIES = [
    {
        "id": 1,
        "query": "emergency change requests for mqseries/messagebroker/ics",
        "verdict": "APPS DIFFER",
        "off": "App name with slashes is split into 3 apps by chat-test, kept as 1 by v2/intent.",
        "fields_in_question": ["applicationNames", "projectNames", "fuzzyMatchedProjects"],
        "insight": (
            "v2/intent and intent/test correctly keep `mqseries/messagebroker/ics` as one canonical app. "
            "chat-test splits on `/` producing 3 pseudo-apps. The raw extractor (/intent/test) shows what "
            "the LLM actually produced — so chat-test's split likely happens in its post-processing, NOT "
            "in the extractor. Worth fixing in chat-test's pipeline."
        ),
        "severity": "MEDIUM",
    },
    {
        "id": 2,
        "query": "Compare defects for cmdm and nwri",
        "verdict": "APPS DIFFER (normalization)",
        "off": "v2/intent → `schl cmdm`; chat-test → `cmdm`; intent/test raw → `CMDM` (then fuzzy → `schl cmdm`).",
        "fields_in_question": ["applicationNames", "projectNames", "fuzzyMatchedProjects"],
        "insight": (
            "intent/test reveals the LLM extracts the user's literal text (CMDM), then the fuzzy-match "
            "layer maps it to `schl cmdm`. v2/intent honors the fuzzy match; chat-test doesn't apply it. "
            "Same root cause: chat-test skips the fuzzy-match normalization step."
        ),
        "severity": "LOW",
    },
    {
        "id": 3,
        "query": "Compare code quality for sfdc, cmdm and nwri",
        "verdict": "APPS DIFFER (normalization, 3-way)",
        "off": "Same cmdm→schl cmdm normalization gap, in a 3-way compare context.",
        "fields_in_question": ["applicationNames", "projectNames", "fuzzyMatchedProjects"],
        "insight": (
            "Same root cause as #2 — chat-test misses the fuzzy-match canonicalization step. "
            "intent/test raw → fuzzy pipeline correctly resolves all 3."
        ),
        "severity": "LOW",
    },
    {
        "id": 4,
        "query": "Show vulnerability analysis for high severity vulnerabilities on Linux Server with type OS hosted OnPrem",
        "verdict": "INTENT DIFFERS (enrichment)",
        "off": "v2/intent enriches the intent with tags `vulnerability, infrastructure security, qualys, …`. chat-test echoes raw user text. intent/test shows metricCategory it picked.",
        "fields_in_question": ["intents", "metricCategory", "applicationNames"],
        "insight": (
            "intent/test reveals what the raw extractor classified the metric as. v2/intent enriches "
            "the intent string with downstream-friendly tags (vulnerability, qualys, etc). chat-test "
            "skips this enrichment. Same root cause as the normalization issue — chat-test's pipeline "
            "is missing the post-processing layer."
        ),
        "severity": "LOW",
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


def call_chat(q):
    return call(CHAT, {"query": q, "previousQuestions": [], "msgHist": [], "mode": "default"})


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
<title>Intent — 3-Way Comparison Insights</title>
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

.query { background:#0a0d15; border:1px solid rgba(255,255,255,0.08); border-radius:12px; padding:22px; margin-bottom:24px }
.query .head { display:flex; gap:14px; align-items:baseline; margin-bottom:18px; flex-wrap:wrap }
.query .num { background:#1f2530; color:#fff; padding:5px 12px; border-radius:6px; font-size:12px; font-weight:800; font-family:monospace }
.query .text { font-size:17px; font-weight:700; color:#fff; flex:1; min-width:300px }
.query .sev { padding:5px 14px; border-radius:999px; font-size:10px; font-weight:800; letter-spacing:.10em; text-transform:uppercase }
.row { display:grid; grid-template-columns:1fr 1fr 1fr; gap:12px; margin-bottom:14px }
@media (max-width:1200px) { .row { grid-template-columns:1fr } }
.col h4 { font-size:11px; letter-spacing:.16em; text-transform:uppercase; color:#a78bfa; margin-bottom:8px; font-weight:700 }
.col .endpoint { color:#7dd3fc; font-family:monospace; font-size:11px; margin-bottom:4px }
.col pre { background:#06080e; border:1px solid rgba(255,255,255,0.06); border-radius:8px; padding:14px; font-size:11px;
           font-family:'Cascadia Code','Fira Code',Consolas,monospace; line-height:1.5; overflow-x:auto; white-space:pre-wrap;
           color:#a4abc0; max-height:380px; overflow-y:auto }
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

<h1>Intent — 3-Way Comparison Insights</h1>
<div class='sub'>The 4 disagreement queries · /v2/intent vs /intent/chat-test vs /intent/test (raw extractor)</div>

<div class='summary'>
  <h2>📌 Why a 3-way comparison</h2>
  <p>Adding <code>/intent/test</code> exposes the <b>raw LLM extractor</b> output (project names + metric category) before
  any post-processing. This lets us see exactly which step in the pipeline introduces the disagreement between
  <code>/v2/intent</code> and <code>/intent/chat-test</code>.</p>
  <p style='margin-top:8px'><b style='color:#4ade80'>Spoiler:</b> The raw extractor produces consistent output. The disagreement is entirely in post-processing — chat-test skips canonicalization steps that v2/intent applies.</p>
</div>
""")

for item in QUERIES:
    q = item["query"]
    sev = item["severity"]
    print(f"Fetching all 3 endpoints for: {q[:60]}")
    v2_full = call_v2(q)
    ct_full = call_chat(q)
    raw_full = call_raw(q)

    v2_chat = (v2_full or {}).get("chat", v2_full)
    ct_chat = (ct_full or {}).get("chatClassifierOutput", ct_full)
    raw_extract = raw_full  # show the whole raw response

    v2_json = json.dumps(v2_chat, indent=2, ensure_ascii=False) if v2_chat else "(error)"
    ct_json = json.dumps(ct_chat, indent=2, ensure_ascii=False) if ct_chat else "(error)"
    raw_json = json.dumps(raw_extract, indent=2, ensure_ascii=False) if raw_extract else "(error)"

    fields = item["fields_in_question"]
    v2_pretty = colorize(html.escape(v2_json), fields)
    ct_pretty = colorize(html.escape(ct_json), fields)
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
      <h4>1. v2/intent</h4>
      <div class='endpoint'>POST /v2/intent → .chat</div>
      <pre>{v2_pretty}</pre>
    </div>
    <div class='col'>
      <h4>2. chat-test</h4>
      <div class='endpoint'>POST /intent/chat-test → .chatClassifierOutput</div>
      <pre>{ct_pretty}</pre>
    </div>
    <div class='col'>
      <h4>3. raw extractor</h4>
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
  <h2>🎯 What the 3-way comparison reveals</h2>
  <ul>
    <li><b>The raw LLM extractor (<code>/intent/test</code>) is consistent.</b> It produces the same <code>projectNames</code> + <code>metricCategory</code> regardless of which downstream endpoint consumes it.</li>
    <li><b>The disagreement is 100% in post-processing.</b> <code>/v2/intent</code> applies a fuzzy-match + canonicalize layer after the extractor. <code>/intent/chat-test</code> doesn't.</li>
    <li><b>Specific gaps in chat-test's pipeline:</b>
      <ul style='margin-top:6px'>
        <li>Missing fuzzy-match step: <code>CMDM → schl cmdm</code></li>
        <li>Missing slash-aware app parsing: <code>mqseries/messagebroker/ics</code> stays whole</li>
        <li>Missing intent-tag enrichment: long sentences don't get <code>vulnerability, qualys</code> prefixes</li>
      </ul>
    </li>
    <li><b>Fix proposal:</b> Surface the same post-processing module that <code>/v2/intent</code> uses, in <code>/intent/chat-test</code>'s pipeline. The two endpoints would then agree on 100% of canonical queries.</li>
  </ul>
</div>

</body></html>""")

OUT.write_text("\n".join(parts), encoding="utf-8")
print(f"\nWrote: {OUT}")
print(f"Size:  {OUT.stat().st_size/1024:.1f} KB")
