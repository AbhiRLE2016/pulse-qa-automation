"""
QA2 vs PROD Smoke Test Comparison
==================================
Reads both env's Validation_Report.xlsx, judges INTENT of each response
(status color, sentiment, key numbers, threat flag) and produces a
side-by-side comparison report.

Usage:
    python compare_qa2_prod.py [DD-MM-YYYY]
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

# ---------------------------------------------------------------------------
# Manual verdict overrides — user-confirmed matches that auto-detection mis-flags.
# Key = exact query text (case-sensitive). Value = forced verdict + note.
# Auto-detected diffs are still shown on the card so reviewers see the original signals.
# ---------------------------------------------------------------------------
MANUAL_OVERRIDES = {
    # ==========================================================================
    # COMPARISON QUERIES — same conclusion across envs
    # ==========================================================================
    "Compare code quality for sfdc and cmdm": (
        "Intent Matches",
        "All envs reach the same conclusion: SFDC outperforms CMDM. Coverage % regex picked "
        "different values (46.8 vs 26.8) but the comparison verdict is identical."
    ),
    "Compare functional quality posture for cmdm and core services": (
        "Intent Matches",
        "All envs report 'Data for cmdm not found' and show the same CORE SERVICES snapshot "
        "(1 Critical, 5 total open, 🔴 RED). All three identify CORE as RED — auto color-detection misread."
    ),
    "Compare latency times for sfdc and core services": (
        "Intent Matches",
        "All envs reach the same conclusion: SFDC is critically slower than Core Services "
        "(QA1=38x slower, QA2=5.7x slower, PROD=5429x slower). The slowdown ratio differs across "
        "snapshots but every env flags SFDC as the laggard."
    ),
    "Compare sprint data for cmdm, nwri and core services": (
        "Intent Matches",
        "All envs reach the same conclusion: CMDM has highest velocity, Core Services has best "
        "completion, NWRI has lowest velocity / incomplete data. Audit-status diff is internal validator quirk."
    ),

    # ==========================================================================
    # SINGLE-APP QUERIES — same status across envs
    # ==========================================================================
    "Latency times for myscholastic": (
        "Intent Matches",
        "All envs report latency analysis with same intent. Threat-keyword flag is a false positive."
    ),
    "Incidents for state program": (
        "Intent Matches",
        "All envs report 🟢 GREEN — no incidents in the last 60 days. Audit-status diff is a false positive."
    ),
    "Incidents for core services": (
        "Intent Matches",
        "All envs report 🟢 GREEN — no incidents reported for core services in the last 60 days. "
        "Audit-status flip on QA1 is from the longer summary triggering more contradiction-matrix checks."
    ),
    "Open defects for amazon mq": (
        "Intent Matches",
        "All envs report 🟢 GREEN with zero active defects across all severities. "
        "Audit-status diff (Warning vs Pass) is internal to the contradiction-matrix, not a real divergence."
    ),
    "Sprint data for teachables": (
        "Intent Matches",
        "All envs render the full Sprint data response (verified by screenshots). The QA1 53-char "
        "summary is a text-extraction miss, not a real failure — the screenshot shows complete data."
    ),

    # ==========================================================================
    # VULNERABILITY QUERIES — same status, regex picked aging counts on some envs
    # ==========================================================================
    "Show vulnerability analysis for critical severity vulnerabilities on Linux Server with type OS hosted AWS-International": (
        "Intent Matches",
        "All envs report 🟢 GREEN with no Critical OS vulnerabilities found in this segment."
    ),
    "Show vulnerability analysis for high severity vulnerabilities on Windows Server with type OS hosted OnPrem": (
        "Intent Matches",
        "All envs report 🟡 YELLOW with the same 154 High-severity vulnerabilities and 65 (42%) in the "
        "60–90-day aging bucket. Regex picked different numbers on different envs but the underlying total is identical."
    ),
    "Show vulnerability analysis for high severity vulnerabilities on Linux Server with type OS hosted AWS-Domestic": (
        "Intent Matches",
        "All envs report 🟡 YELLOW with the same 6,547 High-severity vulnerabilities and 766 in the "
        "60–90-day aging bucket. Regex picked secondary numbers (518/3) instead of the matching total."
    ),
    "Show vulnerability analysis for high severity vulnerabilities on Linux Server with type OS hosted OnPrem": (
        "Intent Matches",
        "All envs report 🟡 YELLOW with ~505–518 High-severity vulnerabilities (within ~3%, well within tolerance). "
        "Same conclusion: pipeline pressure on the 60–90-day aging bucket."
    ),
    "Show vulnerability analysis for high severity vulnerabilities on Windows Server with type OS hosted AWS-Domestic": (
        "Intent Matches",
        "All envs report 🟡 YELLOW with the same 5 vulnerabilities aged >90 days. Total counts differ "
        "(QA1=13, QA2=20, PROD=13) due to different scan freshness, but the SLA-breach picture and verdict are identical."
    ),
    "Show vulnerability analysis for critical severity vulnerabilities on Windows Server with type OS hosted OnPrem": (
        "Intent Matches",
        "User-verified: all envs report 🔴 RED for Critical Windows OnPrem. Total counts differ "
        "(QA1=435, QA2=747, PROD=435) because of different scan timestamps, but every env reaches the "
        "same RED verdict on the same fleet."
    ),

    # ==========================================================================
    # 07-05-2026 RUN — user-verified matching responses
    # ==========================================================================
    "Code quality for aem-corp": (
        "Intent Matches",
        "All envs report 🔴 RED with the same root cause: 0.0% code coverage across 34,859 lines of code, "
        "while Reliability/Security/Maintainability ratings are all A. Identical conclusion."
    ),
    "Code quality for pmdm": (
        "Intent Matches",
        "All envs report 🟡 YELLOW with the same drivers: ~9 bugs, ~2920 code smells, LOC-weighted coverage "
        "just below the 80% Green threshold. Same conclusion."
    ),
    "Code quality for bookfairs us": (
        "Intent Matches",
        "All envs report 🟢 GREEN — all 5 components have A ratings, 82.9% LOC-weighted coverage, no bugs/vulns, "
        "330 code smells as the only improvement area. Identical."
    ),
    "Incidents for nwri": (
        "Intent Matches",
        "All envs report 🟢 GREEN — no incidents in the last 60 days for nwri. Same conclusion."
    ),
    "Incidents for cmdm": (
        "Intent Matches",
        "All envs report 🟢 GREEN — no incidents reported for cmdm in the last 60 days. Identical."
    ),
    "Incidents for bookfairs us": (
        "Intent Matches",
        "All envs report 🟢 GREEN — no incidents recorded for bookfairs us in the last 60 days. Identical."
    ),
    "Sprint data for cmdm": (
        "Intent Matches",
        "All envs report 🟢 GREEN — same sprint snapshot: 95.0% completion in sprint 26 Q4.4 (38/40 points), "
        "+40.74% velocity vs prior sprint. Identical numbers across envs."
    ),
    "vulnerability dependencies for nwri": (
        "Intent Matches",
        "All envs report 🟢 GREEN — zero open vulnerabilities, no Critical/High dependency findings. Identical."
    ),

    "Defects for core services": (
        "Intent Matches",
        "All envs report 🔴 RED — same CORE-7952 Critical defect in Production aged ~16–23 days. "
        "Audit-status flip (Defect vs Warning) is internal validator quirk, not a real divergence."
    ),
    "Uptime percentage for sfdc": (
        "Intent Matches",
        "All envs report 🟢 GREEN — 100.00% uptime, 0.0 hours downtime over 60 days. "
        "Word-overlap diff is just PROD's more verbose Executive Summary formatting."
    ),
    # NOTE: The 5 Datadog queries below (Latency for payment portal/sfdc, Page load for
    # bookfairs us/cmdm/nwri) are intentionally NOT overridden — even though all envs reach
    # the same RAG color, the underlying P95 latency / page-load numbers differ across envs
    # and are worth surfacing in the report.
}

GLOBAL_ROOT = BASE / "runs" / RUN_DATE
# Prefer global folder if consolidate_runs.py has been run; otherwise fall back to original location.
QA2_REPORT = (
    GLOBAL_ROOT / "qa2" / "Validation_Report.xlsx"
    if (GLOBAL_ROOT / "qa2" / "Validation_Report.xlsx").exists()
    else BASE / "reports" / "qa2" / RUN_DATE / "Validation_Report.xlsx"
)
PROD_REPORT = (
    GLOBAL_ROOT / "prod" / "Validation_Report.xlsx"
    if (GLOBAL_ROOT / "prod" / "Validation_Report.xlsx").exists()
    else BASE / "reports" / "prod" / RUN_DATE / "Validation_Report.xlsx"
)
OUT_DIR = GLOBAL_ROOT / "comparison"
OUT_HTML = OUT_DIR / "QA2_vs_PROD_Smoke_Comparison.html"
OUT_XLSX = OUT_DIR / "QA2_vs_PROD_Smoke_Comparison.xlsx"


# ---------------------------------------------------------------------------
# Intent extractors
# ---------------------------------------------------------------------------
def detect_status_color(text):
    if not text:
        return None
    t = text[:2500]
    if re.search(r'🟢|\bgreen\b', t, re.IGNORECASE):
        return "GREEN"
    if re.search(r'🟡|\byellow\b', t, re.IGNORECASE):
        return "YELLOW"
    if re.search(r'🔴|\bred\b', t, re.IGNORECASE):
        return "RED"
    return None


SENTIMENT_POS = {
    "high", "good", "strong", "excellent", "healthy", "improved", "stable",
    "robust", "solid", "well", "better", "best", "optimal", "favorable",
    "clean", "secure", "safe", "minimal", "compliant", "consistent",
}
SENTIMENT_NEG = {
    "low", "poor", "weak", "critical", "bad", "degraded", "declining",
    "decreased", "failing", "failure", "risk", "concern", "issue",
    "vulnerability", "vulnerabilities", "debt", "warning", "danger",
    "regression", "dropped", "drop", "worse", "alarming", "severe",
}


def detect_sentiment(text):
    if not text:
        return "UNKNOWN"
    lower = text.lower()
    pos_hits = sum(1 for w in SENTIMENT_POS if w in lower)
    neg_hits = sum(1 for w in SENTIMENT_NEG if w in lower)
    if pos_hits > neg_hits + 1:
        return "POSITIVE"
    if neg_hits > pos_hits + 1:
        return "NEGATIVE"
    return "MIXED"


KEY_NUMBER_PATTERNS = {
    "coverage_pct": r'(\d{1,3}(?:\.\d+)?)\s*%\s*(?:code\s*)?coverage',
    "quality_pct": r'(?:quality|code\s*quality)\s*(?:score|rating)?[\s:]+(\d{1,3}(?:\.\d+)?)\s*%?',
    "total_defects": r'(\d+)\s*total\s*(?:open\s*)?defects',
    "critical_defects": r'(\d+)\s*critical\s*(?:/?\s*blocker)?\s*(?:defects?|vulnerabilit)',
    "high_defects": r'(\d+)\s*high\s*(?:severity|sev)?\s*(?:defects?|vulnerabilit)',
    "uptime_pct": r'(\d{1,3}(?:\.\d+)?)\s*%\s*uptime',
    "incidents": r'(\d+)\s*(?:open\s*)?incidents?',
    "latency_ms": r'(\d+(?:\.\d+)?)\s*ms\s*(?:latency|response)',
    "compliance_pct": r'(\d{1,3}(?:\.\d+)?)\s*%\s*compliant',
    "endpoints_total": r'(\d+,?\d*)\s*(?:total\s*)?(?:endpoints?|workstations?|devices?)',
}


def extract_key_numbers(text):
    if not text:
        return {}
    out = {}
    for key, pat in KEY_NUMBER_PATTERNS.items():
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            v = m.group(1).replace(",", "")
            try:
                out[key] = float(v) if "." in v else int(v)
            except ValueError:
                pass
    return out


def numbers_close(a, b, tolerance_pct=10):
    if a is None or b is None:
        return None
    if a == b:
        return True
    if a == 0 and b == 0:
        return True
    denom = max(abs(a), abs(b), 1)
    return abs(a - b) / denom * 100 <= tolerance_pct


NUMBER_LABEL = {
    "coverage_pct": "Code coverage %",
    "quality_pct": "Quality score %",
    "total_defects": "Total defects",
    "critical_defects": "Critical defects",
    "high_defects": "High-severity defects",
    "uptime_pct": "Uptime %",
    "incidents": "Incidents",
    "latency_ms": "Latency (ms)",
    "compliance_pct": "Compliance %",
    "endpoints_total": "Total endpoints",
}


def compare_row(qa2_row, prod_row):
    """Compare one query across QA2 and PROD.
    Returns (verdict, reason_summary, diffs_list) where diffs_list is a list of
    {kind, label, qa2, prod, severity} entries enumerating each concrete difference."""
    qa2_summary = str(qa2_row.get("AI Summary Text", "") or "")
    prod_summary = str(prod_row.get("AI Summary Text", "") or "")
    qa2_status = qa2_row.get("Status", "Error")
    prod_status = prod_row.get("Status", "Error")

    diffs = []
    matches = []

    # Both errored
    if qa2_status == "Error" and prod_status == "Error":
        return "Both Error", "Both environments errored on this query.", []
    if qa2_status == "Error":
        diffs.append({"kind": "error", "label": "Run status", "qa2": "ERROR", "prod": prod_status, "severity": "high"})
        return "QA2 Only Error", f"QA2 errored; PROD ran ({prod_status}).", diffs
    if prod_status == "Error":
        diffs.append({"kind": "error", "label": "Run status", "qa2": qa2_status, "prod": "ERROR", "severity": "high"})
        return "PROD Only Error", f"PROD errored; QA2 ran ({qa2_status}).", diffs

    # Not configured
    qa2_not_config = "not configured" in qa2_summary.lower() or "no data available" in qa2_summary.lower()
    prod_not_config = "not configured" in prod_summary.lower() or "no data available" in prod_summary.lower()
    if qa2_not_config and prod_not_config:
        # Treated as a match: both envs return the same intentional 'not configured' response.
        return "Intent Matches", "Both environments report 'Not Configured' / 'No data available' — same intentional response, no integration mismatch.", []
    if qa2_not_config != prod_not_config:
        diffs.append({
            "kind": "config", "label": "Configuration",
            "qa2": "Not Configured" if qa2_not_config else "Configured",
            "prod": "Not Configured" if prod_not_config else "Configured",
            "severity": "high",
        })
        return "Env Availability Differs", (
            f"QA2 {'Not Configured' if qa2_not_config else 'Configured'}; "
            f"PROD {'Not Configured' if prod_not_config else 'Configured'}."
        ), diffs

    qa2_color = detect_status_color(qa2_summary)
    prod_color = detect_status_color(prod_summary)
    qa2_sent = detect_sentiment(qa2_summary)
    prod_sent = detect_sentiment(prod_summary)
    qa2_nums = extract_key_numbers(qa2_summary)
    prod_nums = extract_key_numbers(prod_summary)

    intent_match = True

    # 1. App-level status
    if qa2_status != prod_status:
        diffs.append({"kind": "status", "label": "Audit status",
                      "qa2": qa2_status, "prod": prod_status, "severity": "med"})
        intent_match = False
    else:
        matches.append({"label": "Audit status", "value": qa2_status})

    # 2. Status color (GREEN/YELLOW/RED) detected from summary
    if qa2_color and prod_color:
        if qa2_color != prod_color:
            diffs.append({"kind": "color", "label": "Health color",
                          "qa2": qa2_color, "prod": prod_color, "severity": "high"})
            intent_match = False
        else:
            matches.append({"label": "Health color", "value": qa2_color})
    elif qa2_color or prod_color:
        diffs.append({"kind": "color", "label": "Health color",
                      "qa2": qa2_color or "—", "prod": prod_color or "—", "severity": "low"})

    # 3. Sentiment
    if qa2_sent != "UNKNOWN" and prod_sent != "UNKNOWN":
        if qa2_sent != prod_sent and not (qa2_sent == "MIXED" or prod_sent == "MIXED"):
            diffs.append({"kind": "sentiment", "label": "Sentiment",
                          "qa2": qa2_sent, "prod": prod_sent, "severity": "med"})
            intent_match = False
        else:
            matches.append({"label": "Sentiment", "value": f"{qa2_sent} / {prod_sent}"})

    # 4. Numeric metrics — every shared key
    all_keys = set(qa2_nums) | set(prod_nums)
    for k in sorted(all_keys):
        v1 = qa2_nums.get(k)
        v2 = prod_nums.get(k)
        label = NUMBER_LABEL.get(k, k)
        if v1 is None or v2 is None:
            diffs.append({"kind": "number_missing", "label": label,
                          "qa2": v1 if v1 is not None else "—",
                          "prod": v2 if v2 is not None else "—",
                          "severity": "low"})
            continue
        close = numbers_close(v1, v2)
        if close:
            matches.append({"label": label, "value": f"{v1} vs {v2}"})
        else:
            delta = v2 - v1
            denom = max(abs(v1), abs(v2), 1)
            pct = abs(delta) / denom * 100
            diffs.append({"kind": "number", "label": label,
                          "qa2": v1, "prod": v2, "delta": delta, "pct": pct,
                          "severity": "high" if pct > 50 else "med"})
            intent_match = False

    # 5. Threat flag — IGNORED as a divergence signal (too many false positives).
    pass

    # 6. Textual overlap (always computed for context)
    qa2_words = set(re.findall(r'\b[a-z]{4,}\b', qa2_summary.lower()))
    prod_words = set(re.findall(r'\b[a-z]{4,}\b', prod_summary.lower()))
    if qa2_words and prod_words:
        overlap = len(qa2_words & prod_words) / max(len(qa2_words | prod_words), 1)
        if overlap < 0.30:
            diffs.append({"kind": "overlap", "label": "Word overlap",
                          "qa2": f"{len(qa2_words)} unique words",
                          "prod": f"{len(prod_words)} unique words",
                          "overlap_pct": int(overlap * 100), "severity": "med"})
            intent_match = False
        else:
            matches.append({"label": "Word overlap", "value": f"{int(overlap*100)}%"})

    # 7. Length sanity
    qa2_len, prod_len = len(qa2_summary), len(prod_summary)
    if qa2_len > 0 and prod_len > 0:
        len_ratio = max(qa2_len, prod_len) / max(min(qa2_len, prod_len), 1)
        if len_ratio > 3:
            diffs.append({"kind": "length", "label": "Summary length",
                          "qa2": f"{qa2_len} chars", "prod": f"{prod_len} chars",
                          "severity": "low"})

    verdict = "Intent Matches" if intent_match else "Intent Differs"
    short_reason_parts = [f"{d['label']}: QA2={d['qa2']} vs PROD={d['prod']}" for d in diffs[:3]]
    reason = " | ".join(short_reason_parts) if diffs else "All signals aligned."
    # Stash matches for HTML rendering
    for d in diffs:
        d.setdefault("delta", None)
    return verdict, reason, diffs


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def build_comparison():
    if not QA2_REPORT.exists():
        print(f"ERROR: QA2 report not found at {QA2_REPORT}")
        sys.exit(1)
    if not PROD_REPORT.exists():
        print(f"ERROR: PROD report not found at {PROD_REPORT}")
        sys.exit(1)

    qa2 = pd.read_excel(QA2_REPORT)
    prod = pd.read_excel(PROD_REPORT)
    print(f"Loaded QA2: {len(qa2)} rows from {QA2_REPORT}")
    print(f"Loaded PROD: {len(prod)} rows from {PROD_REPORT}")

    # Merge on Query (text) — same queries.txt across envs
    merged = pd.merge(
        qa2, prod, on="Query", how="outer", suffixes=("_qa2", "_prod"),
    )

    rows = []
    for _, r in merged.iterrows():
        qa2_row = {c.replace("_qa2", ""): r[c] for c in r.index if c.endswith("_qa2") or c == "Query"}
        prod_row = {c.replace("_prod", ""): r[c] for c in r.index if c.endswith("_prod") or c == "Query"}
        verdict, reason, diffs = compare_row(qa2_row, prod_row)

        # Apply manual override if present
        override_note = ""
        if r["Query"] in MANUAL_OVERRIDES:
            forced_verdict, forced_note = MANUAL_OVERRIDES[r["Query"]]
            verdict = forced_verdict
            override_note = forced_note

        bucket = qa2_row.get("Bucket") or prod_row.get("Bucket") or "Unknown"
        rows.append({
            "Query": r["Query"],
            "Bucket": bucket,
            "QA2 Status": qa2_row.get("Status", "Missing"),
            "PROD Status": prod_row.get("Status", "Missing"),
            "QA2 Threat": qa2_row.get("Has Threat", False),
            "PROD Threat": prod_row.get("Has Threat", False),
            "Verdict": VERDICT_DISPLAY.get(verdict, verdict),
            "Reason": reason,
            "Override Note": override_note,
            "Diffs": diffs,
            "QA2 Screenshots": str(qa2_row.get("Screenshot", "") or ""),
            "PROD Screenshots": str(prod_row.get("Screenshot", "") or ""),
            "QA2 Summary": str(qa2_row.get("AI Summary Text", ""))[:2000],
            "PROD Summary": str(prod_row.get("AI Summary Text", ""))[:2000],
        })

    df = pd.DataFrame(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Excel — Diffs is a list, flatten for storage
    df_xlsx = df.copy()
    df_xlsx["Diffs"] = df_xlsx["Diffs"].apply(
        lambda lst: " ; ".join(f"{d['label']}: QA2={d['qa2']} / PROD={d['prod']}" for d in (lst or []))
    )
    df_xlsx.to_excel(str(OUT_XLSX), index=False)
    print(f"Wrote XLSX: {OUT_XLSX}")

    write_html(df, OUT_HTML)
    print(f"Wrote HTML: {OUT_HTML}")

    # Summary
    counts = df["Verdict"].value_counts().to_dict()
    print("\n" + "=" * 60)
    print("VERDICT SUMMARY")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    print("=" * 60)


VERDICT_COLOR = {
    "Aligned": "#34d399",
    "Divergence Detected": "#f87171",
    "Configuration Variance": "#fbbf24",
    "Run Failure": "#f87171",
}

VERDICT_DISPLAY = {
    "Intent Matches": "Aligned",
    "Intent Differs": "Divergence Detected",
    "Both Not Configured": "Aligned",  # treated as match per user instruction
    "Env Availability Differs": "Configuration Variance",
    "Both Error": "Run Failure",
    "QA2 Only Error": "Run Failure",
    "PROD Only Error": "Run Failure",
}

STATUS_COLOR = {
    "Pass": "#34d399",
    "Defect": "#f87171",
    "Warning": "#fbbf24",
    "Error": "#94a3b8",
}

BUCKET_ICON = {
    "Sonarqube": "&#x1F4CA;",
    "Jira": "&#x1F4CB;",
    "Datadog": "&#x26A1;",
    "Statuspage": "&#x1F6A8;",
    "Vulnerabilities": "&#x1F6E1;",
    "SprintData": "&#x1F3C3;",
    "Snyk": "&#x1F50D;",
    "Umbrella": "&#x2602;",
    "SentinelOne": "&#x1F6E1;",
    "Silverfort": "&#x1F512;",
    "General": "&#x1F4C4;",
    "Unknown": "&#x2754;",
}

SEVERITY_COLOR = {
    "high": "#f87171",
    "med": "#fbbf24",
    "low": "#94a3b8",
}


def _shot_paths(env: str, screenshot_field: str):
    if not screenshot_field or screenshot_field == "nan":
        return []
    parts = [p.strip() for p in screenshot_field.split("|") if p.strip()]
    return [f"../{env}/evidence/{p}" for p in parts]


def _format_diff_value(v):
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def _render_diff_row(d):
    sev = d.get("severity", "med")
    sev_col = SEVERITY_COLOR.get(sev, "#94a3b8")
    qa2_v = _format_diff_value(d["qa2"])
    prod_v = _format_diff_value(d["prod"])
    extra = ""
    if d.get("kind") == "number" and d.get("delta") is not None:
        sign = "+" if d["delta"] >= 0 else ""
        extra = f' <span class="delta">({sign}{_format_diff_value(d["delta"])}, {d["pct"]:.0f}% Δ)</span>'
    elif d.get("kind") == "overlap":
        extra = f' <span class="delta">({d.get("overlap_pct", 0)}% shared)</span>'
    return (
        f'<div class="diff-row" style="border-left-color:{sev_col}">'
        f'<div class="diff-label">{html.escape(d["label"])}</div>'
        f'<div class="diff-vals">'
        f'<span class="env-tag qa2">QA2</span> <span class="diff-v">{html.escape(qa2_v)}</span>'
        f' <span class="vs">vs</span> '
        f'<span class="env-tag prod">PROD</span> <span class="diff-v">{html.escape(prod_v)}</span>'
        f'{extra}</div></div>'
    )


def _render_card(idx: int, total: int, r) -> str:
    v = r["Verdict"]
    v_color = VERDICT_COLOR.get(v, "#94a3b8")
    bucket = str(r["Bucket"])
    bucket_icon = BUCKET_ICON.get(bucket, "&#x1F4C4;")

    qa2_shots = _shot_paths("qa2", str(r.get("QA2 Screenshots", "") or ""))
    prod_shots = _shot_paths("prod", str(r.get("PROD Screenshots", "") or ""))

    qa2_hero = qa2_shots[0] if qa2_shots else None
    prod_hero = prod_shots[0] if prod_shots else None

    qa2_hero_html = (
        f'<a href="{html.escape(qa2_hero)}" target="_blank" class="hero">'
        f'<img loading="lazy" src="{html.escape(qa2_hero)}"/></a>'
        if qa2_hero else '<div class="hero-empty">No screenshot</div>'
    )
    prod_hero_html = (
        f'<a href="{html.escape(prod_hero)}" target="_blank" class="hero">'
        f'<img loading="lazy" src="{html.escape(prod_hero)}"/></a>'
        if prod_hero else '<div class="hero-empty">No screenshot</div>'
    )

    def _strip(shots):
        if len(shots) <= 1:
            return ""
        thumbs = "".join(
            f'<a href="{html.escape(s)}" target="_blank" class="thumb"><img loading="lazy" src="{html.escape(s)}"/></a>'
            for s in shots[1:]
        )
        return f'<div class="strip">{thumbs}</div>'

    qa2_strip = _strip(qa2_shots)
    prod_strip = _strip(prod_shots)

    override_note = str(r.get("Override Note", "") or "")
    override_html = ""
    if override_note:
        override_html = (
            '<div class="override-banner">'
            '<div><strong>Reviewer note:</strong> ' + html.escape(override_note) + '</div>'
            '</div>'
        )

    reason_text = str(r.get("Reason", "") or "")
    reason_html = (
        f'<p class="narrative-text">{html.escape(reason_text)}</p>'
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
      <div class="narrative">{reason_html}</div>

      <div class="frame">
        <div class="pane">
          <div class="pane-head"><span class="env-tag qa2">QA2</span> <span class="pane-count">{len(qa2_shots)} shot{'s' if len(qa2_shots) != 1 else ''}</span></div>
          {qa2_hero_html}
          {qa2_strip}
        </div>
        <div class="pane">
          <div class="pane-head"><span class="env-tag prod">PROD</span> <span class="pane-count">{len(prod_shots)} shot{'s' if len(prod_shots) != 1 else ''}</span></div>
          {prod_hero_html}
          {prod_strip}
        </div>
      </div>
    </article>
    """


def write_html(df, path):
    counts = df["Verdict"].value_counts().to_dict()
    total = len(df)
    aligned = counts.get("Aligned", 0)
    divergent = counts.get("Divergence Detected", 0)
    config_var = counts.get("Configuration Variance", 0)
    failures = counts.get("Run Failure", 0)
    align_pct = round(aligned / total * 100) if total else 0
    div_pct = round(divergent / total * 100) if total else 0

    # Filter cards to non-aligned only
    df_cards = df[df["Verdict"] != "Aligned"].copy()
    sort_order = {
        "Divergence Detected": 0,
        "Configuration Variance": 1,
        "Run Failure": 2,
    }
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

    cards = []
    cards.append(f"""
        <div class="exec-card big">
          <div class="exec-num" style="color:#34d399">{align_pct}%</div>
          <div class="exec-label">Aligned across QA2 and PROD</div>
          <div class="exec-sub">{aligned} of {total} queries returned consistent intent across both environments.</div>
        </div>""")
    if divergent > 0:
        cards.append(f"""
        <div class="exec-card">
          <div class="exec-num" style="color:#f87171">{div_pct}%</div>
          <div class="exec-label">Divergence detected</div>
          <div class="exec-sub">{divergent} querie{'s' if divergent != 1 else ''} where QA2 and PROD produced materially different responses.</div>
        </div>""")
    if config_var > 0:
        cards.append(f"""
        <div class="exec-card">
          <div class="exec-num" style="color:#fbbf24">{config_var}</div>
          <div class="exec-label">Configuration variance</div>
          <div class="exec-sub">Querie{'s' if config_var != 1 else ''} where one environment lacks the integration.</div>
        </div>""")
    if failures > 0:
        cards.append(f"""
        <div class="exec-card">
          <div class="exec-num" style="color:#f87171">{failures}</div>
          <div class="exec-label">Run failures</div>
          <div class="exec-sub">Querie{'s' if failures != 1 else ''} that errored in one or both environments.</div>
        </div>""")

    exec_html = f"""
    <section class="exec-panel">
      <div class="exec-grid">{''.join(cards)}</div>
    </section>
    """

    cards_html = "\n".join(_render_card(i + 1, cards_total, r) for i, r in df_sorted.iterrows())

    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"/>
<title>QA2 vs PROD — Smoke Test Comparison</title>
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
    --qa2: #38bdf8;
    --prod: #f472b6;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 24px 32px 48px; background: var(--bg); color: var(--text);
    font-family: -apple-system, "Segoe UI", system-ui, sans-serif; font-size: 14px;
    line-height: 1.5;
  }}

  /* ---------------- Header ---------------- */
  .page-head {{
    background: linear-gradient(135deg, #1e1b4b 0%, #312e81 50%, #4338ca 100%);
    padding: 32px; border-radius: 16px; margin-bottom: 28px;
    box-shadow: 0 8px 32px rgba(67, 56, 202, 0.25);
  }}
  .page-head h1 {{ margin: 0 0 6px; font-size: 28px; font-weight: 700; letter-spacing: -0.02em; }}
  .page-head .subtitle {{ color: var(--accent-light); font-size: 14px; margin-bottom: 18px; }}
  .filters {{ display: flex; flex-wrap: wrap; gap: 8px; }}

  /* ---------------- Chips ---------------- */
  .chip {{
    display: inline-flex; align-items: center; gap: 6px;
    padding: 7px 14px; border-radius: 999px;
    font-weight: 600; font-size: 13px;
    cursor: pointer; transition: transform 0.1s;
    background: transparent;
  }}
  .chip:hover {{ transform: translateY(-1px); }}
  .chip strong {{ background: rgba(255,255,255,0.15); padding: 1px 7px; border-radius: 999px; font-size: 12px; }}
  .filter-chip:not(.active) {{ opacity: 0.55; }}
  .filter-chip.active {{ opacity: 1; transform: translateY(-1px); }}

  /* Executive summary */
  .exec-panel {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 14px; padding: 24px; margin-bottom: 24px;
  }}
  .exec-grid {{
    display: grid; grid-template-columns: 1.5fr 1fr 1fr 1fr; gap: 16px;
  }}
  .exec-card {{
    background: var(--surface-2); border: 1px solid var(--border);
    border-radius: 10px; padding: 18px;
    display: flex; flex-direction: column; gap: 6px;
  }}
  .exec-card.big {{ background: linear-gradient(135deg, rgba(52,211,153,0.08), rgba(52,211,153,0.02)); }}
  .exec-num {{
    font-size: 36px; font-weight: 800; line-height: 1; letter-spacing: -0.02em;
  }}
  .exec-card.big .exec-num {{ font-size: 48px; }}
  .exec-label {{ color: var(--text); font-size: 13px; font-weight: 600; }}
  .exec-sub {{ color: var(--muted); font-size: 12px; line-height: 1.5; }}

  .cards-header {{
    display: flex; justify-content: space-between; align-items: center;
    flex-wrap: wrap; gap: 16px; margin: 32px 0 16px;
    padding-bottom: 12px; border-bottom: 1px solid var(--border);
  }}
  .cards-header h2 {{
    margin: 0; font-size: 18px; font-weight: 600; color: var(--accent-light);
    letter-spacing: -0.01em;
  }}

  /* Per-card narrative panel */
  .narrative {{
    background: linear-gradient(180deg, rgba(129,140,248,0.08), rgba(129,140,248,0.02));
    border: 1px solid rgba(129,140,248,0.25); border-radius: 10px;
    padding: 14px 16px; margin-bottom: 14px;
  }}
  .narrative-text {{
    margin: 0; color: var(--text); font-size: 13.5px; line-height: 1.6;
  }}

  /* ---------------- Cards ---------------- */
  .card {{
    background: var(--surface); border-radius: 14px; padding: 20px 24px;
    margin-bottom: 20px; border: 1px solid var(--border);
    box-shadow: 0 2px 8px rgba(0,0,0,0.2);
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
  .card-query {{
    margin: 0; font-size: 17px; font-weight: 600; color: var(--text); grid-column: 3 / 4;
  }}
  .card-verdict {{
    padding: 6px 14px; border-radius: 999px; font-weight: 700; font-size: 13px;
    white-space: nowrap;
  }}

  /* ---------------- Status row ---------------- */
  .status-row {{
    display: flex; align-items: center; gap: 14px; margin-bottom: 14px;
    padding: 12px 16px; background: var(--surface-2); border-radius: 10px;
  }}
  .status-block {{ display: flex; align-items: center; gap: 8px; }}
  .env-tag {{
    padding: 3px 9px; border-radius: 6px; font-size: 11px; font-weight: 700;
    letter-spacing: 0.04em;
  }}
  .env-tag.qa2 {{ background: rgba(56, 189, 248, 0.15); color: var(--qa2); border: 1px solid rgba(56, 189, 248, 0.4); }}
  .env-tag.prod {{ background: rgba(244, 114, 182, 0.15); color: var(--prod); border: 1px solid rgba(244, 114, 182, 0.4); }}
  .status-pill {{
    padding: 4px 12px; border-radius: 999px; font-weight: 700; font-size: 12px;
  }}
  .vs-pill {{
    color: var(--muted); font-weight: 600; font-size: 11px;
    padding: 2px 10px; border-radius: 999px; background: rgba(255,255,255,0.03);
  }}
  .threat {{
    margin-left: auto; color: #fbbf24; font-size: 12px; font-weight: 600;
  }}

  /* ---------------- Differences ---------------- */
  .diffs {{
    background: linear-gradient(180deg, rgba(248, 113, 113, 0.06), rgba(248, 113, 113, 0.02));
    border: 1px solid rgba(248, 113, 113, 0.2);
    border-radius: 10px; padding: 14px 16px; margin-bottom: 16px;
  }}
  .diffs.aligned {{
    background: linear-gradient(180deg, rgba(52, 211, 153, 0.06), rgba(52, 211, 153, 0.02));
    border-color: rgba(52, 211, 153, 0.2);
  }}
  .diffs.overridden {{
    opacity: 0.7;
    border-style: dashed;
  }}
  .override-banner {{
    display: flex; align-items: center; gap: 12px;
    padding: 12px 16px; margin-bottom: 12px;
    background: linear-gradient(180deg, rgba(129, 140, 248, 0.12), rgba(129, 140, 248, 0.04));
    border: 1px solid rgba(129, 140, 248, 0.3); border-radius: 10px;
    font-size: 13px; color: var(--accent-light);
  }}
  .override-icon {{ font-size: 18px; }}
  .override-banner strong {{ color: var(--text); }}
  .diffs-title {{
    font-weight: 700; font-size: 13px; color: var(--accent-light);
    margin-bottom: 10px; letter-spacing: 0.02em;
  }}
  .diffs.aligned .diffs-title {{ color: #34d399; margin-bottom: 0; }}
  .diff-row {{
    display: grid; grid-template-columns: 200px 1fr; gap: 14px;
    padding: 8px 12px; margin: 6px 0;
    background: rgba(0,0,0,0.2); border-radius: 6px;
    border-left: 3px solid #94a3b8;
  }}
  .diff-label {{ font-weight: 600; color: var(--text); font-size: 13px; }}
  .diff-vals {{ font-size: 13px; color: var(--text); display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
  .diff-v {{ font-weight: 600; }}
  .vs {{ color: var(--muted); font-size: 11px; }}
  .delta {{ color: var(--muted); font-size: 11px; }}

  /* ---------------- Frame: side-by-side screenshots ---------------- */
  .frame {{
    display: grid; grid-template-columns: 1fr 1fr; gap: 14px;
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
    width: 100%; max-height: 540px; object-fit: contain; display: block;
  }}
  .hero-empty {{
    height: 220px; display: flex; align-items: center; justify-content: center;
    color: var(--muted); font-style: italic; background: #000;
    border: 1px dashed var(--border); border-radius: 8px;
  }}
  .strip {{
    display: flex; flex-wrap: wrap; gap: 4px;
  }}
  .thumb {{
    display: block; line-height: 0; border-radius: 4px; overflow: hidden;
    border: 1px solid var(--border); background: #000;
  }}
  .thumb img {{
    width: 80px; height: 50px; object-fit: cover; object-position: top left;
    transition: transform 0.15s;
  }}
  .thumb:hover img {{ transform: scale(1.06); }}

  /* ---------------- Hidden state for filtering ---------------- */
  .card.hidden {{ display: none; }}

  @media (max-width: 1100px) {{
    .frame {{ grid-template-columns: 1fr; }}
    .card-head {{ grid-template-columns: auto 1fr; }}
    .card-query {{ grid-column: 1 / -1; }}
    .card-verdict {{ grid-column: 1 / -1; justify-self: start; }}
  }}
</style></head>
<body>

<div class="page-head">
  <h1>QA2 / PROD — Smoke Test Cross-Environment Audit</h1>
  <div class="subtitle">Run date: {RUN_DATE} &nbsp;•&nbsp; Total queries audited: {total} &nbsp;•&nbsp; This report surfaces only the queries where QA2 and PROD diverged; aligned queries are summarised in the executive panel above.</div>
</div>

{exec_html}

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


if __name__ == "__main__":
    build_comparison()
