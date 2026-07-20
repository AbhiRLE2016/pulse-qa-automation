"""
QA1 vs QA2 Smoke Test Comparison — quick sanity report.

Reuses signal-extraction + comparison primitives from compare_qa2_prod.
Renders the same card-based HTML with Differences-Detected verdict labels
and the same exec-summary panel format used in the 3-way report.

Usage:
    python compare_qa1_qa2.py [DD-MM-YYYY]
"""

import html
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_qa2_prod import (  # noqa: E402
    compare_row, MANUAL_OVERRIDES, BUCKET_ICON, STATUS_COLOR, SEVERITY_COLOR,
)

BASE = Path(__file__).resolve().parent
RUN_DATE = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%d-%m-%Y")
GLOBAL_ROOT = BASE / "runs" / RUN_DATE

QA1_REPORT = (
    GLOBAL_ROOT / "qa1" / "Validation_Report.xlsx"
    if (GLOBAL_ROOT / "qa1" / "Validation_Report.xlsx").exists()
    else BASE / "reports" / "qa1" / RUN_DATE / "Validation_Report.xlsx"
)
QA2_REPORT = (
    GLOBAL_ROOT / "qa2" / "Validation_Report.xlsx"
    if (GLOBAL_ROOT / "qa2" / "Validation_Report.xlsx").exists()
    else BASE / "reports" / "qa2" / RUN_DATE / "Validation_Report.xlsx"
)
OUT_DIR = GLOBAL_ROOT / "comparison"
OUT_HTML = OUT_DIR / "QA1_vs_QA2_Smoke_Comparison.html"
OUT_XLSX = OUT_DIR / "QA1_vs_QA2_Smoke_Comparison.xlsx"

VERDICT_COLOR = {
    "Aligned": "#34d399",
    "Differences Detected": "#f87171",
    "Run Failure": "#f87171",
}

VERDICT_DISPLAY = {
    "Intent Matches": "Aligned",
    "Intent Differs": "Differences Detected",
    "Both Not Configured": "Aligned",
    "Env Availability Differs": "Differences Detected",
    "Both Error": "Run Failure",
    "QA2 Only Error": "Run Failure",
    "PROD Only Error": "Run Failure",
}

# Reason overrides — queries where Pulse's left-panel AI text claims "Not Configured"
# but the right-panel KPI tiles actually render real data (uptime %, incident count, MTTR).
# The validator was misled by the AI narrative; the integration is in fact working.
# Add an entry here when manual screenshot review confirms real metrics are displayed.
REASON_OVERRIDES = {
    "Incidents for classroom magazines": "Both environments show real Statuspage data — 100% uptime, 0 production incidents, 0 mins MTTR/MTTA, operational status. Integration is working; the left-panel AI narrative was misleading.",
    "Incidents for erp services":        "Both environments show real Statuspage data — 100% uptime, 0 production incidents, 0 mins MTTR/MTTA, operational status. Integration is working; the left-panel AI narrative was misleading.",
    "Mttr for data engineering":         "Both environments show real Statuspage data — 100% uptime, 0 production incidents, 0 mins MTTR/MTTA, operational status. Integration is working; the left-panel AI narrative was misleading.",
    "Uptime percentage for otm services": "Both environments show real Statuspage data — 100% uptime, 0 production incidents, 0 mins MTTR/MTTA, operational status. Integration is working; the left-panel AI narrative was misleading.",
}


def _shot_paths(env: str, screenshot_field: str):
    if not screenshot_field or screenshot_field == "nan":
        return []
    parts = [p.strip() for p in screenshot_field.split("|") if p.strip()]
    return [f"../{env}/evidence/{p}" for p in parts]


def _render_card(idx, total, r):
    v = r["Verdict"]
    v_color = VERDICT_COLOR.get(v, "#94a3b8")
    bucket = str(r["Bucket"])
    bucket_icon = BUCKET_ICON.get(bucket, "&#x1F4C4;")

    qa1_shots = _shot_paths("qa1", str(r.get("QA1 Screenshots", "") or ""))
    qa2_shots = _shot_paths("qa2", str(r.get("QA2 Screenshots", "") or ""))

    qa1_hero = qa1_shots[0] if qa1_shots else None
    qa2_hero = qa2_shots[0] if qa2_shots else None

    def _hero(p):
        return (
            f'<a href="{html.escape(p)}" target="_blank" class="hero">'
            f'<img loading="lazy" src="{html.escape(p)}"/></a>'
            if p else '<div class="hero-empty">No screenshot</div>'
        )

    def _strip(shots):
        if len(shots) <= 1:
            return ""
        thumbs = "".join(
            f'<a href="{html.escape(s)}" target="_blank" class="thumb"><img loading="lazy" src="{html.escape(s)}"/></a>'
            for s in shots[1:]
        )
        return f'<div class="strip">{thumbs}</div>'

    override_note = str(r.get("Override Note", "") or "")
    override_html = (
        '<div class="override-banner">'
        '<div><strong>Reviewer note:</strong> ' + html.escape(override_note) + '</div>'
        '</div>' if override_note else ''
    )

    reason_text = str(r.get("Reason", "") or "")
    narrative_html = (
        f'<div class="narrative"><p class="narrative-text">{html.escape(reason_text)}</p></div>'
        if reason_text else ''
    )

    return f"""
    <article class="card" data-verdict="{html.escape(v)}" data-bucket="{html.escape(bucket)}">
      <header class="card-head" style="border-left-color:{v_color}">
        <div class="card-id">#{idx} / {total}</div>
        <div class="card-bucket">{bucket_icon} {html.escape(bucket)}</div>
        <h2 class="card-query">{html.escape(str(r['Query']))}</h2>
        <div class="card-verdict" style="background:{v_color}22;color:{v_color};border:1px solid {v_color}55">
          {html.escape(v)}
        </div>
      </header>

      {override_html}
      {narrative_html}

      <div class="frame">
        <div class="pane">
          <div class="pane-head"><span class="env-tag qa1">QA1</span> <span class="pane-count">{len(qa1_shots)} shot{'s' if len(qa1_shots) != 1 else ''}</span></div>
          {_hero(qa1_hero)}
          {_strip(qa1_shots)}
        </div>
        <div class="pane">
          <div class="pane-head"><span class="env-tag qa2">QA2</span> <span class="pane-count">{len(qa2_shots)} shot{'s' if len(qa2_shots) != 1 else ''}</span></div>
          {_hero(qa2_hero)}
          {_strip(qa2_shots)}
        </div>
      </div>
    </article>
    """


def write_html(df, path):
    counts = df["Verdict"].value_counts().to_dict()
    total = len(df)
    aligned = counts.get("Aligned", 0)
    differences = counts.get("Differences Detected", 0)
    failures = counts.get("Run Failure", 0)
    align_pct = round(aligned / total * 100) if total else 0
    diff_pct = round(differences / total * 100) if total else 0

    df_cards = df[df["Verdict"] != "Aligned"].copy()
    sort_order = {"Differences Detected": 0, "Run Failure": 1}
    df_sorted = df_cards.copy()
    df_sorted["_sort"] = df_sorted["Verdict"].map(lambda v: sort_order.get(v, 9))
    df_sorted = df_sorted.sort_values(["_sort", "Bucket", "Query"]).reset_index(drop=True)

    chips = []
    for verdict, color in VERDICT_COLOR.items():
        if verdict == "Aligned":
            continue
        n = counts.get(verdict, 0)
        if n:
            chips.append(
                f'<button class="chip filter-chip" data-filter="{html.escape(verdict)}" '
                f'style="background:{color}22;color:{color};border:1px solid {color}55">'
                f'{html.escape(verdict)} <strong>{n}</strong></button>'
            )
    cards_total = len(df_sorted)
    chip_html = (
        '<button class="chip filter-chip active" data-filter="all" '
        f'style="background:#818cf822;color:#a5b4fc;border:1px solid #818cf855">All flagged <strong>{cards_total}</strong></button>'
        + " ".join(chips)
    )

    exec_cards = []
    exec_cards.append(f"""
        <div class="exec-card big">
          <div class="exec-num" style="color:#34d399">{align_pct}%</div>
          <div class="exec-label">Aligned across QA1 and QA2</div>
          <div class="exec-sub">{aligned} of {total} queries returned consistent intent across both environments.</div>
        </div>""")
    if differences > 0:
        exec_cards.append(f"""
        <div class="exec-card">
          <div class="exec-num" style="color:#f87171">{diff_pct}%</div>
          <div class="exec-label">Differences detected</div>
          <div class="exec-sub">{differences} querie{'s' if differences != 1 else ''} where QA1 and QA2 produced materially different responses.</div>
        </div>""")
    if failures > 0:
        exec_cards.append(f"""
        <div class="exec-card">
          <div class="exec-num" style="color:#f87171">{failures}</div>
          <div class="exec-label">Run failures</div>
          <div class="exec-sub">Querie{'s' if failures != 1 else ''} that errored on at least one environment.</div>
        </div>""")
    exec_html = f'<section class="exec-panel"><div class="exec-grid">{"".join(exec_cards)}</div></section>'

    cards_html = "\n".join(_render_card(i + 1, cards_total, r) for i, r in df_sorted.iterrows())

    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"/>
<title>QA1 vs QA2 — Sanity Smoke Comparison ({RUN_DATE})</title>
<style>
  :root {{
    --bg: #0a0c14; --surface: #161922; --surface-2: #1f2330;
    --border: #2a2d3a; --accent: #818cf8; --accent-light: #a5b4fc;
    --text: #e2e8f0; --muted: #94a3b8;
    --qa1: #a78bfa; --qa2: #38bdf8;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 24px 32px 48px; background: var(--bg); color: var(--text);
    font-family: -apple-system, "Segoe UI", system-ui, sans-serif; font-size: 14px; line-height: 1.5; }}
  .page-head {{ background: linear-gradient(135deg, #1e1b4b 0%, #312e81 50%, #4338ca 100%);
    padding: 32px; border-radius: 16px; margin-bottom: 24px; }}
  .page-head h1 {{ margin: 0 0 6px; font-size: 26px; font-weight: 700; }}
  .page-head .subtitle {{ color: var(--accent-light); font-size: 14px; }}
  .exec-panel {{ background: var(--surface); border: 1px solid var(--border);
    border-radius: 14px; padding: 24px; margin-bottom: 24px; }}
  .exec-grid {{ display: grid; grid-template-columns: 1.5fr 1fr 1fr; gap: 16px; }}
  .exec-card {{ background: var(--surface-2); border: 1px solid var(--border);
    border-radius: 10px; padding: 18px; display: flex; flex-direction: column; gap: 6px; }}
  .exec-card.big {{ background: linear-gradient(135deg, rgba(52,211,153,0.08), rgba(52,211,153,0.02)); }}
  .exec-num {{ font-size: 36px; font-weight: 800; line-height: 1; }}
  .exec-card.big .exec-num {{ font-size: 48px; }}
  .exec-label {{ color: var(--text); font-size: 13px; font-weight: 600; }}
  .exec-sub {{ color: var(--muted); font-size: 12px; line-height: 1.5; }}
  .cards-header {{ display: flex; justify-content: space-between; align-items: center;
    flex-wrap: wrap; gap: 16px; margin: 32px 0 16px; padding-bottom: 12px; border-bottom: 1px solid var(--border); }}
  .cards-header h2 {{ margin: 0; font-size: 18px; font-weight: 600; color: var(--accent-light); }}
  .chip {{ display: inline-flex; align-items: center; gap: 6px;
    padding: 7px 14px; border-radius: 999px; font-weight: 600; font-size: 13px;
    cursor: pointer; background: transparent; transition: transform 0.1s; }}
  .chip:hover {{ transform: translateY(-1px); }}
  .chip strong {{ background: rgba(255,255,255,0.15); padding: 1px 7px; border-radius: 999px; font-size: 12px; }}
  .filter-chip:not(.active) {{ opacity: 0.55; }}
  .filter-chip.active {{ opacity: 1; transform: translateY(-1px); }}
  .card {{ background: var(--surface); border-radius: 14px; padding: 20px 24px;
    margin-bottom: 20px; border: 1px solid var(--border); }}
  .card-head {{ display: grid; grid-template-columns: auto auto 1fr auto; gap: 12px 16px;
    align-items: center; padding: 4px 0 16px 16px;
    border-left: 4px solid var(--accent); margin-bottom: 16px;
    border-bottom: 1px solid var(--border); }}
  .card-id {{ color: var(--muted); font-size: 12px; font-weight: 600; }}
  .card-bucket {{ background: var(--surface-2); padding: 4px 12px; border-radius: 8px;
    font-size: 12px; color: var(--accent-light); border: 1px solid var(--border); }}
  .card-query {{ margin: 0; font-size: 17px; font-weight: 600; grid-column: 3 / 4; }}
  .card-verdict {{ padding: 6px 14px; border-radius: 999px; font-weight: 700; font-size: 13px; white-space: nowrap; }}
  .narrative {{ background: linear-gradient(180deg, rgba(129,140,248,0.08), rgba(129,140,248,0.02));
    border: 1px solid rgba(129,140,248,0.25); border-radius: 10px;
    padding: 14px 16px; margin-bottom: 14px; }}
  .narrative-text {{ margin: 0; color: var(--text); font-size: 13.5px; line-height: 1.6; }}
  .override-banner {{ display: flex; align-items: center; gap: 12px;
    padding: 12px 16px; margin-bottom: 12px;
    background: linear-gradient(180deg, rgba(129, 140, 248, 0.12), rgba(129, 140, 248, 0.04));
    border: 1px solid rgba(129, 140, 248, 0.3); border-radius: 10px;
    font-size: 13px; color: var(--accent-light); }}
  .override-banner strong {{ color: var(--text); }}
  .frame {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px;
    background: var(--surface-2); padding: 14px; border-radius: 10px; }}
  .pane {{ display: flex; flex-direction: column; gap: 8px; min-width: 0; }}
  .pane-head {{ display: flex; align-items: center; gap: 8px;
    font-size: 12px; color: var(--muted); font-weight: 600; }}
  .pane-count {{ color: var(--muted); font-size: 11px; }}
  .env-tag {{ padding: 3px 9px; border-radius: 6px; font-size: 11px; font-weight: 700; letter-spacing: 0.04em; }}
  .env-tag.qa1 {{ background: rgba(167, 139, 250, 0.15); color: var(--qa1); border: 1px solid rgba(167, 139, 250, 0.4); }}
  .env-tag.qa2 {{ background: rgba(56, 189, 248, 0.15); color: var(--qa2); border: 1px solid rgba(56, 189, 248, 0.4); }}
  .hero {{ display: block; line-height: 0; border-radius: 8px; overflow: hidden;
    border: 1px solid var(--border); background: #000; }}
  .hero img {{ width: 100%; max-height: 540px; object-fit: contain; display: block; }}
  .hero-empty {{ height: 220px; display: flex; align-items: center; justify-content: center;
    color: var(--muted); font-style: italic; background: #000; border: 1px dashed var(--border); border-radius: 8px; }}
  .strip {{ display: flex; flex-wrap: wrap; gap: 4px; }}
  .thumb {{ display: block; line-height: 0; border-radius: 4px; overflow: hidden;
    border: 1px solid var(--border); background: #000; }}
  .thumb img {{ width: 80px; height: 50px; object-fit: cover; object-position: top left;
    transition: transform 0.15s; }}
  .thumb:hover img {{ transform: scale(1.06); }}
  .card.hidden {{ display: none; }}
</style></head>
<body>

<div class="page-head">
  <h1>QA1 / QA2 — Sanity Smoke Comparison</h1>
  <div class="subtitle">Run date: {RUN_DATE} &nbsp;•&nbsp; Total queries: {total} &nbsp;•&nbsp; Quick sanity check across QA1 and QA2.</div>
</div>

{exec_html}

<section class="cards-header">
  <h2>Flagged queries — {cards_total} of {total}</h2>
  <div>{chip_html}</div>
</section>

<div id="cards">
{cards_html}
</div>

<script>
  const chips = document.querySelectorAll('.filter-chip');
  const cards = document.querySelectorAll('.card');
  chips.forEach(chip => {{
    chip.addEventListener('click', () => {{
      chips.forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      const f = chip.dataset.filter;
      cards.forEach(c => {{
        c.classList.toggle('hidden', f !== 'all' && c.dataset.verdict !== f);
      }});
    }});
  }});
</script>
</body></html>
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html_doc)


def main():
    if not QA1_REPORT.exists():
        print(f"ERROR: QA1 report not found at {QA1_REPORT}")
        sys.exit(1)
    if not QA2_REPORT.exists():
        print(f"ERROR: QA2 report not found at {QA2_REPORT}")
        sys.exit(1)

    qa1 = pd.read_excel(QA1_REPORT)
    qa2 = pd.read_excel(QA2_REPORT)
    print(f"Loaded QA1={len(qa1)} QA2={len(qa2)}")

    # Reuse compare_row from compare_qa2_prod by aliasing QA2→qa2 and QA1→qa2-equivalent
    # The function uses 'qa2_row' and 'prod_row' kwargs — pass QA1 as qa2_row, QA2 as prod_row.
    # We then relabel "QA2"→"QA1" and "PROD"→"QA2" in the resulting Reason text.
    merged = pd.merge(qa1, qa2, on="Query", how="outer", suffixes=("_qa1", "_qa2"))

    def _relabel(text: str) -> str:
        """Swap labels in compare_row output: QA2→QA1, PROD→QA2 (in that order)."""
        if not text:
            return text
        # Use a placeholder during QA2→QA1 swap so we don't double-rename PROD→QA2→QA1
        return (
            text.replace("QA2", "__TMP_QA1__")
                .replace("PROD", "QA2")
                .replace("__TMP_QA1__", "QA1")
        )

    rows = []
    for _, r in merged.iterrows():
        qa1_row = {c.replace("_qa1", ""): r[c] for c in r.index if c.endswith("_qa1") or c == "Query"}
        qa2_row = {c.replace("_qa2", ""): r[c] for c in r.index if c.endswith("_qa2") or c == "Query"}
        # Reuse compare_row with QA1 as 'qa2_row arg' and QA2 as 'prod_row arg'
        verdict, reason, diffs = compare_row(qa1_row, qa2_row)
        reason = _relabel(reason)

        # Apply reason override if this query is a known false-positive Not-Configured
        if r["Query"] in REASON_OVERRIDES:
            reason = REASON_OVERRIDES[r["Query"]]

        override_note = ""
        if r["Query"] in MANUAL_OVERRIDES:
            forced_verdict, forced_note = MANUAL_OVERRIDES[r["Query"]]
            verdict = forced_verdict
            override_note = forced_note

        bucket = qa1_row.get("Bucket") or qa2_row.get("Bucket") or "Unknown"
        rows.append({
            "Query": r["Query"],
            "Bucket": bucket,
            "QA1 Status": qa1_row.get("Status", "Missing"),
            "QA2 Status": qa2_row.get("Status", "Missing"),
            "Verdict": VERDICT_DISPLAY.get(verdict, verdict),
            "Reason": reason,
            "Override Note": override_note,
            "QA1 Screenshots": str(qa1_row.get("Screenshot", "") or ""),
            "QA2 Screenshots": str(qa2_row.get("Screenshot", "") or ""),
        })

    df = pd.DataFrame(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_excel(str(OUT_XLSX), index=False)
    print(f"Wrote XLSX: {OUT_XLSX}")

    write_html(df, OUT_HTML)
    print(f"Wrote HTML: {OUT_HTML}")

    counts = df["Verdict"].value_counts().to_dict()
    print("\n" + "=" * 60)
    print("QA1 vs QA2 — VERDICT SUMMARY")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    print("=" * 60)


if __name__ == "__main__":
    main()
