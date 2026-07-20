"""
3-way smoke comparison: QA1 vs QA2 vs PROD.
Card-based HTML report with side-by-side screenshots and an
all-differences breakdown per query.

Usage:
    python compare_3way.py [DD-MM-YYYY]
"""

import html
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Reuse comparison primitives from compare_qa2_prod
sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_qa2_prod import (  # noqa: E402
    detect_status_color, detect_sentiment, extract_key_numbers,
    numbers_close, NUMBER_LABEL, MANUAL_OVERRIDES,
    BUCKET_ICON, STATUS_COLOR, SEVERITY_COLOR,
)

BASE = Path(__file__).resolve().parent
RUN_DATE = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%d-%m-%Y")
GLOBAL_ROOT = BASE / "runs" / RUN_DATE

ENV_REPORT = {
    "qa1": GLOBAL_ROOT / "qa1" / "Validation_Report.xlsx",
    "qa2": GLOBAL_ROOT / "qa2" / "Validation_Report.xlsx",
    "prod": GLOBAL_ROOT / "prod" / "Validation_Report.xlsx",
}

OUT_DIR = GLOBAL_ROOT / "comparison"
OUT_HTML = OUT_DIR / "QA1_vs_QA2_vs_PROD_Smoke_Comparison.html"
OUT_XLSX = OUT_DIR / "QA1_vs_QA2_vs_PROD_Smoke_Comparison.xlsx"

ENV_TINT = {
    "qa1": "#a78bfa",  # purple
    "qa2": "#38bdf8",  # cyan
    "prod": "#f472b6",  # pink
}

VERDICT_COLOR = {
    "Fully Aligned": "#34d399",
    "Differences Detected": "#f87171",
    "Run Failure": "#f87171",
}

VERDICT_ICON = {
    "Fully Aligned": "",
    "Differences Detected": "",
    "Run Failure": "",
}

# Map from internal verdict names (used in compare_three_way) to display labels.
# "Two Match, One Differs", "All Differ", and "Mixed Configuration" all collapse to
# a single "Differences Detected" — the report doesn't distinguish category, only existence.
VERDICT_DISPLAY = {
    "All Match": "Fully Aligned",
    "Two Match, One Differs": "Differences Detected",
    "All Differ": "Differences Detected",
    "All Not Configured": "Fully Aligned",
    "Mixed Configuration": "Differences Detected",
    "One or More Errored": "Run Failure",
}


# ---------------------------------------------------------------------------
# 3-way comparison core
# ---------------------------------------------------------------------------
def extract_signals(row):
    """Return canonical signal dict from one env's row."""
    summary = str(row.get("AI Summary Text", "") or "")
    metric = str(row.get("Metric Cards Text", "") or "")
    body = summary.split("Real-time analytics and visualizations", 1)
    body_text = body[1].strip() if len(body) > 1 else summary.strip()
    return {
        "status": row.get("Status", "Missing"),
        "color": detect_status_color(summary),
        "sentiment": detect_sentiment(summary),
        "numbers": extract_key_numbers(summary),
        "threat": bool(row.get("Has Threat", False)),
        "summary_len": len(summary),
        "body_text": body_text,
        "summary": summary,
        "metric": metric,
        "screenshots": str(row.get("Screenshot", "") or ""),
        "is_not_configured": "not configured" in summary.lower() or "no data available" in summary.lower(),
        "is_error": row.get("Status", "") == "Error",
    }


def compare_three_way(qa1, qa2, prod):
    """Compare all three signals and return (verdict, diffs, narrative, stats).

    narrative: a plain-English summary string explaining where + what differs.
    stats:     dict with match_pct, signals_compared, signals_aligned, etc.
    """
    diffs = []  # entries: {label, qa1, qa2, prod, kind, severity, pairwise_pct?}

    # 1. Errors
    err_envs = [e for e, s in [("QA1", qa1), ("QA2", qa2), ("PROD", prod)] if s["is_error"]]
    if err_envs:
        narrative = f"{', '.join(err_envs)} failed to capture a response. Other env(s) ran but cannot be compared until the failed run is recovered."
        return "One or More Errored", [{
            "kind": "error", "label": "Run status",
            "qa1": qa1["status"], "qa2": qa2["status"], "prod": prod["status"],
            "severity": "high",
        }], narrative, {"match_pct": 0, "signals_compared": 0, "signals_aligned": 0}

    # 2. Not configured
    nc = [qa1["is_not_configured"], qa2["is_not_configured"], prod["is_not_configured"]]
    if all(nc):
        # Treated as a match: all three envs return the same intentional 'not configured' response.
        return "All Match", [], (
            "All three environments return the same 'Not Configured' / 'No data available' response — "
            "this is the intentional system answer, not an error or divergence."
        ), {"match_pct": 100, "signals_compared": 1, "signals_aligned": 1}
    if any(nc):
        nc_envs = [e for e, v in zip(("QA1", "QA2", "PROD"), nc) if v]
        cf_envs = [e for e, v in zip(("QA1", "QA2", "PROD"), nc) if not v]
        narrative = (
            f"{', '.join(nc_envs)} report 'Not Configured' while {', '.join(cf_envs)} have data — "
            f"the integration coverage differs across environments."
        )
        return "Mixed Configuration", [{
            "kind": "config", "label": "Configuration",
            "qa1": "Not Configured" if qa1["is_not_configured"] else "Configured",
            "qa2": "Not Configured" if qa2["is_not_configured"] else "Configured",
            "prod": "Not Configured" if prod["is_not_configured"] else "Configured",
            "severity": "high",
        }], narrative, {"match_pct": 0, "signals_compared": 1, "signals_aligned": 0}

    matches = []  # parallel structure for aligned signals

    # 3. Audit status
    statuses = [qa1["status"], qa2["status"], prod["status"]]
    if len(set(statuses)) == 1:
        matches.append({"label": "Audit status", "value": statuses[0]})
    else:
        diffs.append({
            "kind": "status", "label": "Audit status",
            "qa1": qa1["status"], "qa2": qa2["status"], "prod": prod["status"],
            "severity": "med",
        })

    # 4. Health color
    colors = [qa1["color"], qa2["color"], prod["color"]]
    have_colors = [c for c in colors if c]
    if len(have_colors) >= 2 and len(set(have_colors)) > 1:
        diffs.append({
            "kind": "color", "label": "Health color",
            "qa1": qa1["color"] or "—", "qa2": qa2["color"] or "—", "prod": prod["color"] or "—",
            "severity": "high",
        })
    elif len(have_colors) >= 2:
        matches.append({"label": "Health color", "value": have_colors[0]})

    # 5. Sentiment
    sentiments = [qa1["sentiment"], qa2["sentiment"], prod["sentiment"]]
    real_sentiments = [s for s in sentiments if s != "UNKNOWN"]
    if len(real_sentiments) >= 2 and len(set(real_sentiments)) > 1:
        # Treat MIXED as compatible with anything
        non_mixed = [s for s in real_sentiments if s != "MIXED"]
        if len(set(non_mixed)) > 1:
            diffs.append({
                "kind": "sentiment", "label": "Sentiment",
                "qa1": qa1["sentiment"], "qa2": qa2["sentiment"], "prod": prod["sentiment"],
                "severity": "med",
            })

    # 6. Numbers — every shared key
    all_keys = set(qa1["numbers"]) | set(qa2["numbers"]) | set(prod["numbers"])
    for k in sorted(all_keys):
        v1 = qa1["numbers"].get(k)
        v2 = qa2["numbers"].get(k)
        v3 = prod["numbers"].get(k)
        label = NUMBER_LABEL.get(k, k)
        present = [v for v in (v1, v2, v3) if v is not None]
        if len(present) < 2:
            continue
        pairs_close = all(numbers_close(a, b) for a, b in zip(present, present[1:]))
        if pairs_close:
            matches.append({"label": label, "value": "/".join(str(v) for v in (v1, v2, v3) if v is not None)})
        else:
            # Compute pairwise percent deltas
            def pct(a, b):
                if a is None or b is None:
                    return None
                denom = max(abs(a), abs(b), 1)
                return round(abs(a - b) / denom * 100, 1)
            pairwise = {
                "qa1_vs_qa2": pct(v1, v2),
                "qa1_vs_prod": pct(v1, v3),
                "qa2_vs_prod": pct(v2, v3),
            }
            diffs.append({
                "kind": "number", "label": label,
                "qa1": v1 if v1 is not None else "—",
                "qa2": v2 if v2 is not None else "—",
                "prod": v3 if v3 is not None else "—",
                "severity": "high",
                "pairwise_pct": pairwise,
            })

    # 7. Threat — IGNORED as a divergence signal (per user feedback: too many false positives
    # from words like 'block', 'malware' that legitimately appear in security-tool output).
    # We still compute it for the per-card threat badge, but don't add it to diffs.
    pass

    # 8. Word overlap (pairwise)
    words = {}
    for tag, sig in (("qa1", qa1), ("qa2", qa2), ("prod", prod)):
        words[tag] = set(re.findall(r"\b[a-z]{4,}\b", sig["summary"].lower()))

    pairs = [("qa1", "qa2"), ("qa1", "prod"), ("qa2", "prod")]
    overlaps = {}
    for a, b in pairs:
        if not words[a] or not words[b]:
            continue
        o = len(words[a] & words[b]) / max(len(words[a] | words[b]), 1)
        overlaps[f"{a}-{b}"] = int(o * 100)

    low_overlap = [k for k, v in overlaps.items() if v < 30]
    if low_overlap:
        diffs.append({
            "kind": "overlap", "label": "Word overlap",
            "qa1": f"{len(words['qa1'])} words",
            "qa2": f"{len(words['qa2'])} words",
            "prod": f"{len(words['prod'])} words",
            "severity": "low",
            "overlaps": overlaps,
        })

    # Stats — % of compared signals that aligned
    signals_compared = len(diffs) + len(matches)
    signals_aligned = len(matches)
    match_pct = round(signals_aligned / signals_compared * 100) if signals_compared else 100

    # Determine verdict + odd env
    odd_env = None
    if not diffs:
        verdict = "All Match"
    else:
        def odd_env_for(d):
            vals = [d.get("qa1"), d.get("qa2"), d.get("prod")]
            if len(set(map(str, vals))) == 2:
                from collections import Counter
                ctr = Counter(map(str, vals))
                odd = [k for k, v in ctr.items() if v == 1]
                if odd:
                    odd_idx = list(map(str, vals)).index(odd[0])
                    return ["qa1", "qa2", "prod"][odd_idx]
            return None
        odd_envs = [odd_env_for(d) for d in diffs if d.get("kind") != "overlap"]
        odd_envs = [o for o in odd_envs if o]
        if odd_envs and len(set(odd_envs)) == 1:
            verdict = "Two Match, One Differs"
            odd_env = odd_envs[0]
        else:
            verdict = "All Differ"

    # Build plain-English narrative
    narrative = _build_narrative(verdict, diffs, matches, match_pct, odd_env, overlaps)

    stats = {
        "match_pct": match_pct,
        "signals_compared": signals_compared,
        "signals_aligned": signals_aligned,
        "diffs_count": len(diffs),
        "odd_env": odd_env,
        "overlaps": overlaps,
    }
    return verdict, diffs, narrative, stats


def _build_narrative(verdict, diffs, matches, match_pct, odd_env, overlaps):
    """Plain-English summary of the comparison outcome."""
    if verdict == "All Match":
        parts = [f"All three environments agree on every signal checked ({match_pct}% match)."]
        if matches:
            parts.append(
                "Aligned on: " + ", ".join(m["label"] for m in matches[:5]) + "."
            )
        if overlaps:
            avg_ov = round(sum(overlaps.values()) / len(overlaps))
            parts.append(f"AI summary text overlap averages {avg_ov}% across pairs.")
        return " ".join(parts)

    if verdict == "Two Match, One Differs":
        odd_label = odd_env.upper() if odd_env else "one env"
        other_envs = [e.upper() for e in ("qa1", "qa2", "prod") if e != odd_env]
        parts = [
            f"{odd_label} stands out — {' and '.join(other_envs)} agree, {odd_label} reports differently."
        ]
        # Detail every diff in plain language
        for d in diffs:
            qa1v = _format_v(d.get("qa1", "—"))
            qa2v = _format_v(d.get("qa2", "—"))
            prodv = _format_v(d.get("prod", "—"))
            label = d["label"]
            kind = d.get("kind")
            if kind == "number" and "pairwise_pct" in d:
                pp = d["pairwise_pct"]
                # which pair is the biggest gap?
                items = [(k, v) for k, v in pp.items() if v is not None]
                if items:
                    biggest = max(items, key=lambda x: x[1])
                    parts.append(
                        f"On '{label}': QA1={qa1v} | QA2={qa2v} | PROD={prodv} "
                        f"(biggest gap: {biggest[0].replace('_vs_', ' vs ').upper()} = {biggest[1]}%)."
                    )
            elif kind == "color":
                parts.append(
                    f"On 'Health color': QA1 says {qa1v}, QA2 says {qa2v}, PROD says {prodv} — "
                    f"which means the three envs reach different RAG verdicts on this query."
                )
            elif kind == "status":
                parts.append(
                    f"Audit verdict differs: QA1={qa1v}, QA2={qa2v}, PROD={prodv}."
                )
            elif kind == "threat":
                parts.append(
                    f"Threat keywords detected: QA1={qa1v}, QA2={qa2v}, PROD={prodv} "
                    f"(can be a false-positive from words like 'block')."
                )
            elif kind == "sentiment":
                parts.append(
                    f"AI sentiment differs: QA1={qa1v}, QA2={qa2v}, PROD={prodv}."
                )
            elif kind == "overlap":
                parts.append(
                    f"Word overlap is low — phrasing diverges: " + ", ".join(
                        f"{k.upper().replace('-', ' vs ')}: {v}%" for k, v in (d.get('overlaps') or {}).items()
                    ) + "."
                )
            else:
                parts.append(f"{label}: QA1={qa1v}, QA2={qa2v}, PROD={prodv}.")
        parts.append(f"({match_pct}% of all signals still aligned across the three envs.)")
        return " ".join(parts)

    if verdict == "All Differ":
        parts = [f"All three environments produce materially different data on this query ({match_pct}% of signals aligned)."]
        for d in diffs:
            qa1v = _format_v(d.get("qa1", "—"))
            qa2v = _format_v(d.get("qa2", "—"))
            prodv = _format_v(d.get("prod", "—"))
            label = d["label"]
            extra = ""
            if d.get("kind") == "number" and "pairwise_pct" in d:
                pp = d["pairwise_pct"]
                items = [(k, v) for k, v in pp.items() if v is not None]
                if items:
                    extra = " (deltas: " + ", ".join(
                        f"{k.replace('_vs_', ' vs ').upper()} {v}%" for k, v in items
                    ) + ")"
            parts.append(f"On '{label}': QA1={qa1v} / QA2={qa2v} / PROD={prodv}{extra}.")
        return " ".join(parts)

    return ""


# ---------------------------------------------------------------------------
# Build report
# ---------------------------------------------------------------------------
def _shot_paths(env: str, screenshot_field: str):
    if not screenshot_field or screenshot_field == "nan":
        return []
    parts = [p.strip() for p in screenshot_field.split("|") if p.strip()]
    return [f"../{env}/evidence/{p}" for p in parts]


def _format_v(v):
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def _render_diff_row(d):
    sev = d.get("severity", "med")
    sev_col = SEVERITY_COLOR.get(sev, "#94a3b8")
    extra = ""
    if d.get("kind") == "overlap":
        ov = d.get("overlaps", {})
        extra = "<br/><span class='delta'>Pairwise word overlap — " + " &nbsp;|&nbsp; ".join(
            f"{p.upper().replace('-', ' vs ')}: <strong>{v}%</strong>" for p, v in ov.items()
        ) + "</span>"
    elif d.get("kind") == "number" and "pairwise_pct" in d:
        pp = d["pairwise_pct"]
        items = [(k, v) for k, v in pp.items() if v is not None]
        if items:
            extra = "<br/><span class='delta'>Pairwise % difference — " + " &nbsp;|&nbsp; ".join(
                f"{k.replace('_vs_', ' vs ').upper()}: <strong>{v}%</strong>" for k, v in items
            ) + "</span>"
    return (
        f'<div class="diff-row" style="border-left-color:{sev_col}">'
        f'<div class="diff-label">{html.escape(d["label"])}</div>'
        f'<div class="env-vals">'
        f'<div class="env-cell qa1"><span class="env-tag qa1">QA1</span> <span class="env-v">{html.escape(_format_v(d.get("qa1", "—")))}</span></div>'
        f'<div class="env-cell qa2"><span class="env-tag qa2">QA2</span> <span class="env-v">{html.escape(_format_v(d.get("qa2", "—")))}</span></div>'
        f'<div class="env-cell prod"><span class="env-tag prod">PROD</span> <span class="env-v">{html.escape(_format_v(d.get("prod", "—")))}</span></div>'
        f'</div>{extra}</div>'
    )


def _render_card(idx, total, r):
    v = r["Verdict"]
    v_color = VERDICT_COLOR.get(v, "#94a3b8")
    bucket = str(r["Bucket"])
    bucket_icon = BUCKET_ICON.get(bucket, "&#x1F4C4;")

    shots = {e: _shot_paths(e, str(r.get(f"{e.upper()} Screenshots", "") or "")) for e in ("qa1", "qa2", "prod")}

    override_note = str(r.get("Override Note", "") or "")
    override_html = ""
    if override_note:
        override_html = (
            '<div class="override-banner">'
            '<div><strong>Reviewer note:</strong> ' + html.escape(override_note) + '</div>'
            '</div>'
        )

    # Match-percent gauge + narrative
    match_pct = int(r.get("Match %", 0) or 0)
    odd_env = str(r.get("Odd Env", "") or "")
    narrative = str(r.get("Narrative", "") or "")
    pct_color = "#34d399" if match_pct >= 80 else ("#fbbf24" if match_pct >= 50 else "#f87171")
    odd_chip = ""
    if odd_env:
        odd_color = ENV_TINT.get(odd_env, "#94a3b8")
        odd_chip = (
            f'<span class="odd-chip" style="background:{odd_color}22;color:{odd_color};border:1px solid {odd_color}55">'
            f'Outlier env: {odd_env.upper()}</span>'
        )
    narrative_html = f"""
        <div class="narrative">
          <div class="narrative-head">
            <div class="match-gauge">
              <span class="match-num" style="color:{pct_color}">{match_pct}%</span>
              <span class="match-label">signal alignment</span>
            </div>
            {odd_chip}
          </div>
          <p class="narrative-text">{html.escape(narrative)}</p>
        </div>
    """ if narrative else ""

    # Three-pane screenshot frame
    panes = []
    for env in ("qa1", "qa2", "prod"):
        env_shots = shots[env]
        hero = env_shots[0] if env_shots else None
        hero_html = (
            f'<a href="{html.escape(hero)}" target="_blank" class="hero">'
            f'<img loading="lazy" src="{html.escape(hero)}"/></a>'
            if hero else '<div class="hero-empty">No screenshot</div>'
        )
        strip_html = ""
        if len(env_shots) > 1:
            strip_html = '<div class="strip">' + "".join(
                f'<a href="{html.escape(s)}" target="_blank" class="thumb"><img loading="lazy" src="{html.escape(s)}"/></a>'
                for s in env_shots[1:]
            ) + '</div>'
        panes.append(f"""
        <div class="pane pane-{env}">
          <div class="pane-head"><span class="env-tag {env}">{env.upper()}</span> <span class="pane-count">{len(env_shots)} shot{'s' if len(env_shots) != 1 else ''}</span></div>
          {hero_html}
          {strip_html}
        </div>
        """)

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

      <div class="frame frame-3">
        {''.join(panes)}
      </div>
    </article>
    """


def _build_executive_summary(df):
    """Compute aggregate stats for the top-level summary panel."""
    total = len(df)
    counts = df["Verdict"].value_counts().to_dict()
    aligned = counts.get("All Match", 0) + counts.get("All Not Configured", 0)
    one_off = counts.get("Two Match, One Differs", 0)
    all_diff = counts.get("All Differ", 0)
    mixed = counts.get("Mixed Configuration", 0)
    errored = counts.get("One or More Errored", 0)

    align_pct = round(aligned / total * 100) if total else 0
    one_off_pct = round(one_off / total * 100) if total else 0
    all_diff_pct = round(all_diff / total * 100) if total else 0

    # Per-bucket breakdown
    bucket_stats = []
    for bucket, group in df.groupby("Bucket"):
        n = len(group)
        match = sum(1 for v in group["Verdict"] if v in ("All Match", "All Not Configured"))
        bucket_stats.append({
            "bucket": bucket,
            "total": n,
            "match": match,
            "match_pct": round(match / n * 100) if n else 0,
        })
    bucket_stats.sort(key=lambda x: x["match_pct"], reverse=True)

    # Per-env odd-one count
    env_odd_counts = {"qa1": 0, "qa2": 0, "prod": 0}
    for _, r in df.iterrows():
        if r["Verdict"] == "Two Match, One Differs":
            odd = str(r.get("Odd Env", "") or "")
            if odd in env_odd_counts:
                env_odd_counts[odd] += 1

    # Average match-% across all queries
    avg_match_pct = round(df["Match %"].mean()) if total else 0

    return {
        "total": total,
        "aligned": aligned,
        "align_pct": align_pct,
        "one_off": one_off,
        "one_off_pct": one_off_pct,
        "all_diff": all_diff,
        "all_diff_pct": all_diff_pct,
        "mixed": mixed,
        "errored": errored,
        "bucket_stats": bucket_stats,
        "env_odd_counts": env_odd_counts,
        "avg_match_pct": avg_match_pct,
    }


def _build_executive_summary_v2(df):
    """Compute aggregate stats using the simplified verdict labels."""
    total = len(df)
    counts = df["Verdict"].value_counts().to_dict()
    aligned = counts.get("Fully Aligned", 0)
    differences = counts.get("Differences Detected", 0)
    errored = counts.get("Run Failure", 0)

    align_pct = round(aligned / total * 100) if total else 0
    diff_pct = round(differences / total * 100) if total else 0

    # Per-bucket breakdown
    bucket_stats = []
    for bucket, group in df.groupby("Bucket"):
        n = len(group)
        match = sum(1 for v in group["Verdict"] if v == "Fully Aligned")
        bucket_stats.append({
            "bucket": bucket,
            "total": n,
            "match": match,
            "match_pct": round(match / n * 100) if n else 0,
        })
    bucket_stats.sort(key=lambda x: x["match_pct"], reverse=True)

    avg_match_pct = round(df["Match %"].mean()) if total else 0

    return {
        "total": total,
        "aligned": aligned,
        "align_pct": align_pct,
        "differences": differences,
        "diff_pct": diff_pct,
        "errored": errored,
        "bucket_stats": bucket_stats,
        "avg_match_pct": avg_match_pct,
    }


def _render_exec_summary(ex):
    bucket_rows = "".join(
        f'<tr>'
        f'<td>{html.escape(b["bucket"])}</td>'
        f'<td class="num">{b["match"]}/{b["total"]}</td>'
        f'<td><div class="bar"><div class="bar-fill" style="width:{b["match_pct"]}%;background:{"#34d399" if b["match_pct"]>=80 else "#fbbf24" if b["match_pct"]>=50 else "#f87171"}"></div></div></td>'
        f'<td class="num"><strong>{b["match_pct"]}%</strong></td>'
        f'</tr>'
        for b in ex["bucket_stats"]
    )

    cards_html = []
    cards_html.append(f"""
        <div class="exec-card big">
          <div class="exec-num" style="color:#34d399">{ex['align_pct']}%</div>
          <div class="exec-label">Fully aligned across all environments</div>
          <div class="exec-sub">{ex['aligned']} of {ex['total']} queries returned consistent intent across QA1, QA2, and PROD.</div>
        </div>""")
    if ex['differences'] > 0:
        cards_html.append(f"""
        <div class="exec-card">
          <div class="exec-num" style="color:#f87171">{ex['diff_pct']}%</div>
          <div class="exec-label">Differences detected</div>
          <div class="exec-sub">{ex['differences']} querie{'s' if ex['differences'] != 1 else ''} where at least one environment diverged from the others.</div>
        </div>""")
    if ex['errored'] > 0:
        cards_html.append(f"""
        <div class="exec-card">
          <div class="exec-num" style="color:#f87171">{ex['errored']}</div>
          <div class="exec-label">Run failures</div>
          <div class="exec-sub">Querie{'s' if ex['errored'] != 1 else ''} that errored on at least one environment.</div>
        </div>""")
    cards_html.append(f"""
        <div class="exec-card">
          <div class="exec-num">{ex['avg_match_pct']}%</div>
          <div class="exec-label">Average signal alignment</div>
          <div class="exec-sub">Mean alignment across the full query set, weighted equally per query.</div>
        </div>""")

    return f"""
    <section class="exec-panel">
      <div class="exec-grid">{''.join(cards_html)}</div>
      <details class="exec-bucket-table">
        <summary>Per-tool alignment breakdown</summary>
        <table>
          <thead><tr><th>Tool / Bucket</th><th>Aligned</th><th>Visual</th><th>Alignment %</th></tr></thead>
          <tbody>{bucket_rows}</tbody>
        </table>
      </details>
    </section>
    """


def write_html(df, path):
    counts = df["Verdict"].value_counts().to_dict()
    total = len(df)
    exec_summary = _build_executive_summary_v2(df)
    # Filter the per-card list to non-aligned queries only (executive summary still covers full set).
    df_cards = df[df["Verdict"] != "Fully Aligned"].copy()

    sort_order = {
        "Differences Detected": 0,
        "Run Failure": 1,
    }
    df_sorted = df_cards.copy()
    df_sorted["_sort"] = df_sorted["Verdict"].map(lambda v: sort_order.get(v, 9))
    df_sorted = df_sorted.sort_values(["_sort", "Bucket", "Query"]).reset_index(drop=True)

    # Filter chips only cover the non-aligned verdicts (since aligned cards aren't displayed).
    chips = []
    for verdict, color in VERDICT_COLOR.items():
        if verdict == "Fully Aligned":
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
        f'<button class="chip filter-chip active" data-filter="all" '
        f'style="background:#818cf822;color:#a5b4fc;border:1px solid #818cf855">All flagged <strong>{cards_total}</strong></button>'
        + " ".join(chips)
    )

    cards_html = "\n".join(_render_card(i + 1, cards_total, r) for i, r in df_sorted.iterrows())

    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"/>
<title>QA1 vs QA2 vs PROD — Smoke Test Comparison</title>
<style>
  :root {{
    --bg: #0a0c14;
    --surface: #161922;
    --surface-2: #1f2330;
    --border: #2a2d3a;
    --accent: #818cf8;
    --accent-light: #a5b4fc;
    --text: #e2e8f0;
    --muted: #94a3b8;
    --qa1: #a78bfa;
    --qa2: #38bdf8;
    --prod: #f472b6;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 24px 32px 48px; background: var(--bg); color: var(--text);
    font-family: -apple-system, "Segoe UI", system-ui, sans-serif; font-size: 14px;
    line-height: 1.5;
  }}
  .page-head {{
    background: linear-gradient(135deg, #1e1b4b 0%, #312e81 50%, #4338ca 100%);
    padding: 32px; border-radius: 16px; margin-bottom: 28px;
    box-shadow: 0 8px 32px rgba(67, 56, 202, 0.25);
  }}
  .page-head h1 {{ margin: 0 0 6px; font-size: 28px; font-weight: 700; }}
  .page-head .subtitle {{ color: var(--accent-light); font-size: 14px; margin-bottom: 18px; }}
  .filters {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  .chip {{
    display: inline-flex; align-items: center; gap: 6px;
    padding: 7px 14px; border-radius: 999px;
    font-weight: 600; font-size: 13px; cursor: pointer;
    background: transparent; transition: transform 0.1s;
  }}
  .chip:hover {{ transform: translateY(-1px); }}
  .chip strong {{ background: rgba(255,255,255,0.15); padding: 1px 7px; border-radius: 999px; font-size: 12px; }}
  .filter-chip:not(.active) {{ opacity: 0.55; }}
  .filter-chip.active {{ opacity: 1; transform: translateY(-1px); }}

  .cards-header {{
    display: flex; justify-content: space-between; align-items: center;
    flex-wrap: wrap; gap: 16px; margin: 32px 0 16px;
    padding-bottom: 12px; border-bottom: 1px solid var(--border);
  }}
  .cards-header h2 {{
    margin: 0; font-size: 18px; font-weight: 600; color: var(--accent-light);
    letter-spacing: -0.01em;
  }}

  /* Executive summary */
  .exec-panel {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 14px; padding: 24px; margin-bottom: 24px;
  }}
  .exec-grid {{
    display: grid; grid-template-columns: 1.5fr 1fr 1fr 1fr; gap: 16px;
    margin-bottom: 16px;
  }}
  .exec-card {{
    background: var(--surface-2); border: 1px solid var(--border);
    border-radius: 10px; padding: 18px;
    display: flex; flex-direction: column; gap: 4px;
  }}
  .exec-card.big {{ background: linear-gradient(135deg, rgba(52,211,153,0.08), rgba(52,211,153,0.02)); }}
  .exec-num {{
    font-size: 36px; font-weight: 800; line-height: 1; letter-spacing: -0.02em;
  }}
  .exec-card.big .exec-num {{ font-size: 48px; }}
  .exec-label {{ color: var(--text); font-size: 13px; font-weight: 600; }}
  .exec-sub {{ color: var(--muted); font-size: 12px; }}
  .exec-odd-summary {{
    padding: 12px 16px; background: var(--surface-2); border-radius: 8px;
    font-size: 13px; color: var(--muted); margin-bottom: 12px;
  }}
  .exec-odd-summary strong {{ color: var(--text); }}
  .exec-bucket-table {{ background: var(--surface-2); border-radius: 8px; padding: 12px 16px; }}
  .exec-bucket-table > summary {{ cursor: pointer; color: var(--accent-light); font-weight: 600; }}
  .exec-bucket-table table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
  .exec-bucket-table th, .exec-bucket-table td {{
    text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border);
    font-size: 13px;
  }}
  .exec-bucket-table th {{ color: var(--accent-light); font-weight: 600; font-size: 12px; }}
  .exec-bucket-table .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .bar {{
    width: 140px; height: 8px; background: rgba(255,255,255,0.05);
    border-radius: 4px; overflow: hidden;
  }}
  .bar-fill {{ height: 100%; transition: width 0.3s; }}

  /* Narrative panel inside each card */
  .narrative {{
    background: linear-gradient(180deg, rgba(129,140,248,0.08), rgba(129,140,248,0.02));
    border: 1px solid rgba(129,140,248,0.25); border-radius: 10px;
    padding: 14px 16px; margin-bottom: 14px;
  }}
  .narrative-head {{
    display: flex; align-items: center; gap: 12px; margin-bottom: 10px;
    flex-wrap: wrap;
  }}
  .match-gauge {{
    display: inline-flex; align-items: baseline; gap: 8px;
    padding: 6px 14px; border-radius: 999px;
    background-size: 100% 100%; background-color: rgba(255,255,255,0.04);
    border: 1px solid var(--border);
    background: linear-gradient(90deg, transparent, transparent);
  }}
  .match-num {{ font-size: 18px; font-weight: 800; }}
  .match-label {{ font-size: 11px; color: var(--muted); font-weight: 600; }}
  .odd-chip {{
    padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 700;
  }}
  .diffs-count {{
    color: var(--muted); font-size: 12px; font-weight: 600;
    margin-left: auto;
  }}
  .narrative-text {{
    margin: 0; color: var(--text); font-size: 13.5px; line-height: 1.6;
  }}

  .card {{
    background: var(--surface); border-radius: 14px; padding: 20px 24px;
    margin-bottom: 20px; border: 1px solid var(--border);
  }}
  .card-head {{
    display: grid; grid-template-columns: auto auto 1fr auto; gap: 12px 16px;
    align-items: center; padding: 4px 0 16px 16px;
    border-left: 4px solid var(--accent); margin-bottom: 16px;
    border-bottom: 1px solid var(--border);
  }}
  .card-id {{ color: var(--muted); font-size: 12px; font-weight: 600; }}
  .card-bucket {{
    background: var(--surface-2); padding: 4px 12px; border-radius: 8px;
    font-size: 12px; color: var(--accent-light); border: 1px solid var(--border);
  }}
  .card-query {{ margin: 0; font-size: 17px; font-weight: 600; grid-column: 3 / 4; }}
  .card-verdict {{
    padding: 6px 14px; border-radius: 999px; font-weight: 700; font-size: 13px;
    white-space: nowrap;
  }}

  .status-row {{
    display: flex; align-items: center; gap: 14px; margin-bottom: 14px;
    padding: 12px 16px; background: var(--surface-2); border-radius: 10px;
    flex-wrap: wrap;
  }}
  .status-block {{ display: flex; align-items: center; gap: 8px; }}
  .env-tag {{
    padding: 3px 9px; border-radius: 6px; font-size: 11px; font-weight: 700;
    letter-spacing: 0.04em;
  }}
  .env-tag.qa1 {{ background: rgba(167, 139, 250, 0.15); color: var(--qa1); border: 1px solid rgba(167, 139, 250, 0.4); }}
  .env-tag.qa2 {{ background: rgba(56, 189, 248, 0.15); color: var(--qa2); border: 1px solid rgba(56, 189, 248, 0.4); }}
  .env-tag.prod {{ background: rgba(244, 114, 182, 0.15); color: var(--prod); border: 1px solid rgba(244, 114, 182, 0.4); }}
  .status-pill {{ padding: 4px 12px; border-radius: 999px; font-weight: 700; font-size: 12px; }}
  .threat {{ margin-left: auto; color: #fbbf24; font-size: 12px; font-weight: 600; }}

  .diffs {{
    background: linear-gradient(180deg, rgba(248, 113, 113, 0.06), rgba(248, 113, 113, 0.02));
    border: 1px solid rgba(248, 113, 113, 0.2);
    border-radius: 10px; padding: 14px 16px; margin-bottom: 16px;
  }}
  .diffs.aligned {{
    background: linear-gradient(180deg, rgba(52, 211, 153, 0.06), rgba(52, 211, 153, 0.02));
    border-color: rgba(52, 211, 153, 0.2);
  }}
  .diffs.overridden {{ opacity: 0.7; border-style: dashed; }}
  .diffs-title {{
    font-weight: 700; font-size: 13px; color: var(--accent-light);
    margin-bottom: 10px; letter-spacing: 0.02em;
  }}
  .diffs.aligned .diffs-title {{ color: #34d399; margin-bottom: 0; }}
  .diff-row {{
    padding: 8px 12px; margin: 6px 0;
    background: rgba(0,0,0,0.2); border-radius: 6px;
    border-left: 3px solid #94a3b8;
  }}
  .diff-label {{ font-weight: 600; color: var(--text); font-size: 13px; margin-bottom: 6px; }}
  .env-vals {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }}
  .env-cell {{
    display: flex; align-items: center; gap: 6px;
    padding: 4px 8px; border-radius: 4px; background: rgba(255,255,255,0.02);
    font-size: 13px;
  }}
  .env-v {{ font-weight: 600; }}
  .delta {{ color: var(--muted); font-size: 11px; }}

  .override-banner {{
    display: flex; align-items: center; gap: 12px;
    padding: 12px 16px; margin-bottom: 12px;
    background: linear-gradient(180deg, rgba(129, 140, 248, 0.12), rgba(129, 140, 248, 0.04));
    border: 1px solid rgba(129, 140, 248, 0.3); border-radius: 10px;
    font-size: 13px; color: var(--accent-light);
  }}
  .override-icon {{ font-size: 18px; }}
  .override-banner strong {{ color: var(--text); }}

  .frame {{
    display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 14px;
    background: var(--surface-2); padding: 14px; border-radius: 10px;
  }}
  .pane {{ display: flex; flex-direction: column; gap: 8px; min-width: 0; }}
  .pane-head {{
    display: flex; align-items: center; gap: 8px;
    font-size: 12px; color: var(--muted); font-weight: 600;
  }}
  .pane-count {{ color: var(--muted); font-size: 11px; }}
  .hero {{
    display: block; line-height: 0; border-radius: 8px; overflow: hidden;
    border: 1px solid var(--border); background: #000;
  }}
  .hero img {{
    width: 100%; max-height: 460px; object-fit: contain; display: block;
  }}
  .hero-empty {{
    height: 200px; display: flex; align-items: center; justify-content: center;
    color: var(--muted); font-style: italic; background: #000;
    border: 1px dashed var(--border); border-radius: 8px;
  }}
  .strip {{ display: flex; flex-wrap: wrap; gap: 4px; }}
  .thumb {{
    display: block; line-height: 0; border-radius: 4px; overflow: hidden;
    border: 1px solid var(--border); background: #000;
  }}
  .thumb img {{
    width: 70px; height: 44px; object-fit: cover; object-position: top left;
    transition: transform 0.15s;
  }}
  .thumb:hover img {{ transform: scale(1.06); }}

  .card.hidden {{ display: none; }}

  @media (max-width: 1280px) {{
    .frame {{ grid-template-columns: 1fr; }}
    .env-vals {{ grid-template-columns: 1fr; }}
    .card-head {{ grid-template-columns: auto 1fr; }}
    .card-query {{ grid-column: 1 / -1; }}
    .card-verdict {{ grid-column: 1 / -1; justify-self: start; }}
  }}
</style></head>
<body>

<div class="page-head">
  <h1>QA1 / QA2 / PROD — Smoke Test Cross-Environment Audit</h1>
  <div class="subtitle">Run date: {RUN_DATE} &nbsp;•&nbsp; Total queries audited: {total} &nbsp;•&nbsp; This report surfaces only the queries where one or more environments diverged from the others; aligned queries are summarised in the executive panel above.</div>
</div>

{_render_exec_summary(exec_summary)}

<section class="cards-header">
  <h2>Flagged queries — {cards_total} of {total}</h2>
  <div class="filters">{chip_html}</div>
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
    for env, p in ENV_REPORT.items():
        if not p.exists():
            print(f"ERROR: {env.upper()} report not found at {p}")
            sys.exit(1)

    qa1 = pd.read_excel(ENV_REPORT["qa1"])
    qa2 = pd.read_excel(ENV_REPORT["qa2"])
    prod = pd.read_excel(ENV_REPORT["prod"])
    print(f"Loaded QA1={len(qa1)} QA2={len(qa2)} PROD={len(prod)}")

    queries = sorted(set(qa1["Query"]) | set(qa2["Query"]) | set(prod["Query"]))
    print(f"Distinct queries: {len(queries)}")

    rows = []
    for q in queries:
        qa1_rows = qa1[qa1["Query"] == q]
        qa2_rows = qa2[qa2["Query"] == q]
        prod_rows = prod[prod["Query"] == q]

        qa1_row = qa1_rows.iloc[0].to_dict() if len(qa1_rows) else {}
        qa2_row = qa2_rows.iloc[0].to_dict() if len(qa2_rows) else {}
        prod_row = prod_rows.iloc[0].to_dict() if len(prod_rows) else {}

        sig_qa1 = extract_signals(qa1_row)
        sig_qa2 = extract_signals(qa2_row)
        sig_prod = extract_signals(prod_row)

        verdict, diffs, narrative, stats = compare_three_way(sig_qa1, sig_qa2, sig_prod)

        override_note = ""
        if q in MANUAL_OVERRIDES:
            forced, note = MANUAL_OVERRIDES[q]
            if forced == "Intent Matches":
                # Force All Match — the human verifier confirmed the same intent across envs.
                verdict = "All Match"
                narrative = (
                    "[MANUAL OVERRIDE] " + note +
                    (" Auto-detection originally flagged: " + narrative if diffs else "")
                )
            override_note = note

        bucket = qa1_row.get("Bucket") or qa2_row.get("Bucket") or prod_row.get("Bucket") or "Unknown"
        display_verdict = VERDICT_DISPLAY.get(verdict, verdict)
        rows.append({
            "Query": q,
            "Bucket": bucket,
            "QA1 Status": qa1_row.get("Status", "Missing"),
            "QA2 Status": qa2_row.get("Status", "Missing"),
            "PROD Status": prod_row.get("Status", "Missing"),
            "QA1 Threat": bool(qa1_row.get("Has Threat", False)),
            "QA2 Threat": bool(qa2_row.get("Has Threat", False)),
            "PROD Threat": bool(prod_row.get("Has Threat", False)),
            "Verdict": display_verdict,
            "Narrative": narrative,
            "Match %": stats.get("match_pct", 0),
            "Diffs Count": stats.get("diffs_count", 0),
            "Odd Env": stats.get("odd_env") or "",
            "Override Note": override_note,
            "Diffs": diffs,
            "Stats": stats,
            "QA1 Screenshots": str(qa1_row.get("Screenshot", "") or ""),
            "QA2 Screenshots": str(qa2_row.get("Screenshot", "") or ""),
            "PROD Screenshots": str(prod_row.get("Screenshot", "") or ""),
        })

    df = pd.DataFrame(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    df_xlsx = df.copy()
    df_xlsx["Diffs"] = df_xlsx["Diffs"].apply(
        lambda lst: " ; ".join(
            f"{d['label']}: QA1={d.get('qa1','-')} / QA2={d.get('qa2','-')} / PROD={d.get('prod','-')}"
            for d in (lst or [])
        )
    )
    df_xlsx = df_xlsx.drop(columns=["Stats"], errors="ignore")
    df_xlsx.to_excel(str(OUT_XLSX), index=False)
    print(f"Wrote XLSX: {OUT_XLSX}")

    write_html(df, OUT_HTML)
    print(f"Wrote HTML: {OUT_HTML}")

    counts = df["Verdict"].value_counts().to_dict()
    print("\n" + "=" * 60)
    print("3-WAY VERDICT SUMMARY")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    print("=" * 60)


if __name__ == "__main__":
    main()
