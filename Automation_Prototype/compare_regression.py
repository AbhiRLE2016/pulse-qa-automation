"""
QA2 vs PROD regression comparison — side-by-side screenshots for queries
that have been captured in BOTH envs (intersection of progress.xlsx).

Safe to re-run mid-regression — picks up whatever has landed so far.

Usage:
    python compare_regression.py [DD-MM-YYYY]
"""

import html
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent
RUN_DATE = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%d-%m-%Y")

QA2_PROGRESS = BASE / "qa2_regression" / "runs" / RUN_DATE / "_progress.xlsx"
PROD_PROGRESS = BASE / "prod_regression" / "runs" / RUN_DATE / "_progress.xlsx"
QA2_RUN_DIR = BASE / "qa2_regression" / "runs" / RUN_DATE
PROD_RUN_DIR = BASE / "prod_regression" / "runs" / RUN_DATE

OUT_DIR = BASE / "regression" / "runs" / RUN_DATE / "comparison"
OUT_HTML = OUT_DIR / "QA2_vs_PROD_Regression_Comparison.html"
OUT_XLSX = OUT_DIR / "QA2_vs_PROD_Regression_Comparison.xlsx"

BUCKET_ICON = {
    "Sonarqube": "&#x1F4CA;",
    "Jira": "&#x1F4CB;",
    "Datadog": "&#x26A1;",
    "Statuspage": "&#x1F6A8;",
    "Vulnerabilities": "&#x1F6E1;",
    "SprintData": "&#x1F3C3;",
    "Snyk": "&#x1F50D;",
    "Other": "&#x1F4C4;",
}

STATUS_COLOR = {
    "OK": "#34d399",
    "TIMEOUT": "#fbbf24",
    "LEFT_EMPTY": "#fbbf24",
    "RIGHT_EMPTY": "#fbbf24",
    "SKIPPED_CLIENT_ERROR": "#f87171",
    "ERROR": "#f87171",
}


def _files_for(run_dir: Path, app: str, bucket: str, files_field: str):
    """Resolve relative screenshot paths from the Files column."""
    if not files_field or pd.isna(files_field):
        return []
    parts = [p.strip() for p in str(files_field).split(",") if p.strip()]
    out = []
    for p in parts:
        # Files column has just the filename — full path is {run_dir}/{app}/{bucket}/{filename}
        full = run_dir / app / bucket / p
        if full.exists():
            # Compute path relative to the comparison HTML (lives in regression/runs/{date}/comparison/)
            try:
                rel = full.relative_to(BASE)
                # From regression/runs/{date}/comparison/ go up to BASE then back into the env path
                out.append(f"../../../../{rel.as_posix()}")
            except ValueError:
                out.append(str(full))
    return out


def main():
    if not QA2_PROGRESS.exists():
        print(f"ERROR: QA2 progress not found at {QA2_PROGRESS}")
        sys.exit(1)
    if not PROD_PROGRESS.exists():
        print(f"ERROR: PROD progress not found at {PROD_PROGRESS}")
        sys.exit(1)

    qa2 = pd.read_excel(QA2_PROGRESS, sheet_name="Progress")
    prod = pd.read_excel(PROD_PROGRESS, sheet_name="Progress")
    print(f"Loaded QA2={len(qa2)} rows, PROD={len(prod)} rows")

    qa2_idx = {(str(r["App"]), str(r["Query"])): r for _, r in qa2.iterrows()}
    prod_idx = {(str(r["App"]), str(r["Query"])): r for _, r in prod.iterrows()}
    shared = sorted(set(qa2_idx.keys()) & set(prod_idx.keys()), key=lambda x: (x[0], x[1]))
    print(f"Shared (App, Query) pairs in BOTH envs: {len(shared)}")

    rows = []
    for app, query in shared:
        q = qa2_idx[(app, query)]
        p = prod_idx[(app, query)]
        bucket = str(q.get("Bucket") or p.get("Bucket") or "Other")
        qa2_files = _files_for(QA2_RUN_DIR, app, bucket, q.get("Files"))
        prod_files = _files_for(PROD_RUN_DIR, app, bucket, p.get("Files"))
        qa2_status = str(q.get("Status", "?"))
        prod_status = str(p.get("Status", "?"))
        qa2_shots = int(q.get("Screenshots", 0) or 0)
        prod_shots = int(p.get("Screenshots", 0) or 0)
        status_match = qa2_status == prod_status
        shots_close = abs(qa2_shots - prod_shots) <= 1
        structural_match = status_match and shots_close
        rows.append({
            "App": app,
            "Bucket": bucket,
            "Query": query,
            "QA2 Status": qa2_status,
            "PROD Status": prod_status,
            "QA2 Shots": qa2_shots,
            "PROD Shots": prod_shots,
            "Status Match": status_match,
            "Shots Close": shots_close,
            "Structural Match": structural_match,
            "QA2 Files": "|".join(qa2_files),
            "PROD Files": "|".join(prod_files),
        })

    df = pd.DataFrame(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.drop(columns=["QA2 Files", "PROD Files"]).to_excel(str(OUT_XLSX), index=False)
    print(f"Wrote XLSX: {OUT_XLSX}")

    write_html(df, OUT_HTML, len(qa2), len(prod))
    print(f"Wrote HTML: {OUT_HTML}")

    # Stats
    n = len(df) or 1
    structural = int(df["Structural Match"].sum())
    status_aligned = int(df["Status Match"].sum())
    shots_aligned = int(df["Shots Close"].sum())
    print()
    print("=" * 60)
    print(f"Structural alignment summary ({len(df)} shared queries)")
    print(f"  Same status:         {status_aligned}/{n} ({status_aligned/n*100:.1f}%)")
    print(f"  Shot count close:    {shots_aligned}/{n} ({shots_aligned/n*100:.1f}%)")
    print(f"  Full structural ✓:   {structural}/{n} ({structural/n*100:.1f}%)")
    print("=" * 60)


def _render_card(idx, total, r):
    bucket = str(r["Bucket"])
    bucket_icon = BUCKET_ICON.get(bucket, "&#x1F4C4;")
    qa2_status = str(r["QA2 Status"])
    prod_status = str(r["PROD Status"])
    qa2_col = STATUS_COLOR.get(qa2_status, "#94a3b8")
    prod_col = STATUS_COLOR.get(prod_status, "#94a3b8")
    qa2_files = [f for f in str(r["QA2 Files"]).split("|") if f]
    prod_files = [f for f in str(r["PROD Files"]).split("|") if f]
    structural = bool(r["Structural Match"])
    badge_color = "#34d399" if structural else "#fbbf24"
    badge_text = "Structurally Aligned" if structural else "Structural Diff"

    def _hero(p):
        return (
            f'<a href="{html.escape(p)}" target="_blank" class="hero">'
            f'<img loading="lazy" src="{html.escape(p)}"/></a>'
            if p else '<div class="hero-empty">No screenshot</div>'
        )

    def _strip(files):
        if len(files) <= 1:
            return ""
        return '<div class="strip">' + "".join(
            f'<a href="{html.escape(f)}" target="_blank" class="thumb"><img loading="lazy" src="{html.escape(f)}"/></a>'
            for f in files[1:]
        ) + '</div>'

    qa2_hero = qa2_files[0] if qa2_files else None
    prod_hero = prod_files[0] if prod_files else None

    return f"""
    <article class="card" data-match="{'1' if structural else '0'}" data-bucket="{html.escape(bucket)}">
      <header class="card-head" style="border-left-color:{badge_color}">
        <div class="card-id">#{idx} / {total}</div>
        <div class="card-bucket">{bucket_icon} {html.escape(bucket)}</div>
        <div class="card-app">{html.escape(str(r['App']))}</div>
        <h2 class="card-query">{html.escape(str(r['Query']))}</h2>
        <div class="card-verdict" style="background:{badge_color}22;color:{badge_color};border:1px solid {badge_color}55">
          {html.escape(badge_text)}
        </div>
      </header>

      <div class="status-row">
        <div class="status-block">
          <span class="env-tag qa2">QA2</span>
          <span class="status-pill" style="background:{qa2_col}22;color:{qa2_col};border:1px solid {qa2_col}55">{html.escape(qa2_status)}</span>
          <span class="shots-pill">{r['QA2 Shots']} shot{'s' if r['QA2 Shots']!=1 else ''}</span>
        </div>
        <div class="status-block">
          <span class="env-tag prod">PROD</span>
          <span class="status-pill" style="background:{prod_col}22;color:{prod_col};border:1px solid {prod_col}55">{html.escape(prod_status)}</span>
          <span class="shots-pill">{r['PROD Shots']} shot{'s' if r['PROD Shots']!=1 else ''}</span>
        </div>
      </div>

      <div class="frame">
        <div class="pane">
          <div class="pane-head"><span class="env-tag qa2">QA2</span></div>
          {_hero(qa2_hero)}
          {_strip(qa2_files)}
        </div>
        <div class="pane">
          <div class="pane-head"><span class="env-tag prod">PROD</span></div>
          {_hero(prod_hero)}
          {_strip(prod_files)}
        </div>
      </div>
    </article>
    """


def write_html(df, path, qa2_total, prod_total):
    n = len(df) or 1
    aligned = int(df["Structural Match"].sum())
    diff = n - aligned
    align_pct = round(aligned / n * 100)
    diff_pct = round(diff / n * 100)

    # Sort: differences first, then by app + query
    df_sorted = df.copy()
    df_sorted["_sort"] = df_sorted["Structural Match"].astype(int)
    df_sorted = df_sorted.sort_values(["_sort", "Bucket", "App", "Query"]).reset_index(drop=True)

    cards_html = "\n".join(_render_card(i + 1, n, r) for i, r in df_sorted.iterrows())

    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"/>
<title>QA2 vs PROD — Regression Comparison ({RUN_DATE})</title>
<style>
  :root {{
    --bg: #0a0c14; --surface: #161922; --surface-2: #1f2330;
    --border: #2a2d3a; --accent: #818cf8; --accent-light: #a5b4fc;
    --text: #e2e8f0; --muted: #94a3b8;
    --qa2: #38bdf8; --prod: #f472b6;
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
  .exec-grid {{ display: grid; grid-template-columns: 1.5fr 1fr 1fr 1fr; gap: 16px; }}
  .exec-card {{ background: var(--surface-2); border: 1px solid var(--border);
    border-radius: 10px; padding: 18px; display: flex; flex-direction: column; gap: 6px; }}
  .exec-card.big {{ background: linear-gradient(135deg, rgba(52,211,153,0.08), rgba(52,211,153,0.02)); }}
  .exec-num {{ font-size: 36px; font-weight: 800; line-height: 1; }}
  .exec-card.big .exec-num {{ font-size: 48px; }}
  .exec-label {{ color: var(--text); font-size: 13px; font-weight: 600; }}
  .exec-sub {{ color: var(--muted); font-size: 12px; line-height: 1.5; }}
  .card {{ background: var(--surface); border-radius: 14px; padding: 20px 24px;
    margin-bottom: 20px; border: 1px solid var(--border); }}
  .card-head {{ display: grid; grid-template-columns: auto auto auto 1fr auto; gap: 12px 16px;
    align-items: center; padding: 4px 0 16px 16px;
    border-left: 4px solid var(--accent); margin-bottom: 16px;
    border-bottom: 1px solid var(--border); }}
  .card-id {{ color: var(--muted); font-size: 12px; font-weight: 600; }}
  .card-bucket {{ background: var(--surface-2); padding: 4px 12px; border-radius: 8px;
    font-size: 12px; color: var(--accent-light); border: 1px solid var(--border); }}
  .card-app {{ background: rgba(129,140,248,0.15); color: var(--accent-light);
    padding: 4px 12px; border-radius: 8px; font-size: 12px; font-weight: 600; }}
  .card-query {{ margin: 0; font-size: 16px; font-weight: 600; grid-column: 4 / 5; }}
  .card-verdict {{ padding: 6px 14px; border-radius: 999px; font-weight: 700; font-size: 13px; white-space: nowrap; }}
  .status-row {{ display: flex; align-items: center; gap: 14px; margin-bottom: 14px;
    padding: 12px 16px; background: var(--surface-2); border-radius: 10px; flex-wrap: wrap; }}
  .status-block {{ display: flex; align-items: center; gap: 8px; }}
  .env-tag {{ padding: 3px 9px; border-radius: 6px; font-size: 11px; font-weight: 700; letter-spacing: 0.04em; }}
  .env-tag.qa2 {{ background: rgba(56, 189, 248, 0.15); color: var(--qa2); border: 1px solid rgba(56, 189, 248, 0.4); }}
  .env-tag.prod {{ background: rgba(244, 114, 182, 0.15); color: var(--prod); border: 1px solid rgba(244, 114, 182, 0.4); }}
  .status-pill {{ padding: 4px 12px; border-radius: 999px; font-weight: 700; font-size: 12px; }}
  .shots-pill {{ color: var(--muted); font-size: 12px; }}
  .frame {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px;
    background: var(--surface-2); padding: 14px; border-radius: 10px; }}
  .pane {{ display: flex; flex-direction: column; gap: 8px; min-width: 0; }}
  .pane-head {{ display: flex; align-items: center; gap: 8px;
    font-size: 12px; color: var(--muted); font-weight: 600; }}
  .hero {{ display: block; line-height: 0; border-radius: 8px; overflow: hidden;
    border: 1px solid var(--border); background: #000; }}
  .hero img {{ width: 100%; max-height: 480px; object-fit: contain; display: block; }}
  .hero-empty {{ height: 200px; display: flex; align-items: center; justify-content: center;
    color: var(--muted); font-style: italic; background: #000;
    border: 1px dashed var(--border); border-radius: 8px; }}
  .strip {{ display: flex; flex-wrap: wrap; gap: 4px; }}
  .thumb {{ display: block; line-height: 0; border-radius: 4px; overflow: hidden;
    border: 1px solid var(--border); background: #000; }}
  .thumb img {{ width: 80px; height: 50px; object-fit: cover; object-position: top left; transition: transform 0.15s; }}
  .thumb:hover img {{ transform: scale(1.06); }}
</style></head>
<body>

<div class="page-head">
  <h1>QA2 / PROD — Regression Comparison (snapshot)</h1>
  <div class="subtitle">Run date: {RUN_DATE} &nbsp;•&nbsp; QA2 captured so far: {qa2_total} queries &nbsp;•&nbsp; PROD captured so far: {prod_total} queries &nbsp;•&nbsp; Shared (in both envs): {n}</div>
  <div class="subtitle">Note: regression captures screenshots only. This report compares structural alignment (status + shot count) and surfaces side-by-side screenshots for visual review. Both regressions are still in progress; this is a mid-run snapshot.</div>
</div>

<section class="exec-panel">
  <div class="exec-grid">
    <div class="exec-card big">
      <div class="exec-num" style="color:#34d399">{align_pct}%</div>
      <div class="exec-label">Structurally aligned</div>
      <div class="exec-sub">{aligned} of {n} shared queries: same wait-gate status and screenshot counts within ±1 between QA2 and PROD.</div>
    </div>
    <div class="exec-card">
      <div class="exec-num" style="color:#fbbf24">{diff_pct}%</div>
      <div class="exec-label">Structural difference</div>
      <div class="exec-sub">{diff} querie{'s' if diff != 1 else ''} where status or shot count diverged. Differences shown first below.</div>
    </div>
    <div class="exec-card">
      <div class="exec-num">{qa2_total}</div>
      <div class="exec-label">QA2 captured</div>
      <div class="exec-sub">queries completed so far on QA2 regression run.</div>
    </div>
    <div class="exec-card">
      <div class="exec-num">{prod_total}</div>
      <div class="exec-label">PROD captured</div>
      <div class="exec-sub">queries completed so far on PROD regression run.</div>
    </div>
  </div>
</section>

<div id="cards">
{cards_html}
</div>

</body></html>
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html_doc)


if __name__ == "__main__":
    main()
