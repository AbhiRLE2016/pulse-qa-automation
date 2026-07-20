"""
Automation Prototype - AI Summary vs Metric Card Validator
==========================================================
Targets: Annotet Pulse (pulse.example.internal)

Logs into Okta, loops through queries from queries.txt, waits for the
AI summary and visualization panels to load, captures screenshots,
extracts text, compares summary against metrics, and logs results
to an Excel report.

Usage:
    python validator.py
"""

import os
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

# Fix Windows console encoding
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR.parent / ".env")

APP_URL = "https://pulse.example.internal"
USERNAME = os.getenv("APP_USERNAME")
PASSWORD = os.getenv("APP_PASSWORD")

SESSION_DIR = BASE_DIR.parent / "session_data"
QUERIES_FILE = BASE_DIR / "queries.txt"

# Date-stamped output folders
RUN_DATE = datetime.now().strftime("%d-%m-%Y")
EVIDENCE_DIR = BASE_DIR / "evidence" / RUN_DATE
REPORTS_DIR = BASE_DIR / "reports" / RUN_DATE
REPORT_FILE = REPORTS_DIR / "Validation_Report.xlsx"
HTML_REPORT_FILE = REPORTS_DIR / "Smoke_Test_Report.html"

TIMEOUT_MS = 90_000  # Max wait for elements
AI_SUMMARY_POLL_INTERVAL = 3_000  # Poll every 3s for AI summary completion
AI_SUMMARY_MAX_WAIT = 120_000  # Max 2 min for AI summary to finish

# ---------------------------------------------------------------------------
# Bucket classification — maps query keywords to bucket names
# ---------------------------------------------------------------------------
BUCKET_MAP = {
    # SentinelOne (must check before "sentinel" partial matches)
    "sentinelone": "SentinelOne",
    "sentinel one": "SentinelOne",
    # Umbrella
    "umbrella": "Umbrella",
    # Silverfort
    "silverfort": "Silverfort",
    # Snyk
    "snyk": "Snyk",
    "vulnerability dependencies": "Snyk",
    # Sprint Data
    "sprint data": "SprintData",
    "sprint dashboard": "SprintData",
    # Jira
    "functional quality": "Jira",
    "defects for": "Jira",
    "defects of": "Jira",
    "the defects": "Jira",
    # Datadog
    "latency": "Datadog",
    "page load": "Datadog",
    "performance": "Datadog",
    # Statuspage / Opsgenie / Site24x7
    "uptime": "Statuspage",
    "incidents": "Statuspage",
    "mtta": "Statuspage",
    "mttr": "Statuspage",
    "change requests": "Statuspage",
    # Vulnerabilities
    "vulnerabilit": "Vulnerabilities",
    "remediation": "Vulnerabilities",
}

# Buckets that need extra wait time (heavy charts / security graphs)
SLOW_BUCKETS = {"SentinelOne", "Umbrella", "Snyk", "Vulnerabilities", "Silverfort"}

# Security buckets — highlighted in Security Posture section
SECURITY_BUCKETS = {"SentinelOne", "Umbrella", "Snyk", "Vulnerabilities", "Silverfort"}

# Threat keywords — rows with these get red highlight in HTML report
THREAT_KEYWORDS = [
    "threat", "infection", "infected", "malware", "blocked", "block",
    "ransomware", "trojan", "exploit", "compromised", "quarantine",
    "attack", "breach", "intrusion", "phishing",
]


def classify_bucket(query_text: str) -> str:
    """Classify a query into a bucket based on keywords."""
    lower = query_text.lower()
    for keyword, bucket in BUCKET_MAP.items():
        if keyword in lower:
            return bucket
    # Default bucket for code quality queries
    if any(w in lower for w in ["code quality", "code coverage", "maintainability", "reliability", "compare code"]):
        return "Sonarqube"
    return "General"


# ---------------------------------------------------------------------------
# Okta Login
# ---------------------------------------------------------------------------
def handle_okta_login(page):
    """Handle 2-step Okta SSO login if redirected."""
    if "okta" not in page.url.lower():
        print("  Already authenticated — skipping Okta login.")
        return

    print("  Okta login page detected. Authenticating...")

    # Wait for page to render
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)

    # Step 1: Username
    username_field = (
        page.query_selector('input[name="identifier"]')
        or page.query_selector('input[type="text"]')
    )
    if username_field and username_field.is_visible():
        username_field.fill(USERNAME)
        print(f"    Entered username: {USERNAME}")
        next_btn = page.query_selector('input[type="submit"]')
        if next_btn:
            next_btn.click()
            print("    Clicked 'Next'")
            page.wait_for_timeout(3000)

    # Step 2: Password
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)
    password_field = page.query_selector('input[type="password"]')
    if password_field and password_field.is_visible():
        password_field.fill(PASSWORD)
        print("    Entered password")
        verify_btn = page.query_selector('input[type="submit"]')
        if verify_btn:
            verify_btn.click()
            print("    Clicked 'Verify'")

    # Wait for redirect back to app
    try:
        page.wait_for_url("**example.internal**", timeout=45000)
    except Exception:
        print(f"    Warning: still on {page.url}")

    page.wait_for_load_state("networkidle", timeout=30000)
    page.wait_for_timeout(5000)
    print(f"  Login complete. URL: {page.url}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def load_queries() -> list[dict]:
    """Load test queries from queries.txt (one query per line, # lines are skipped)."""
    with open(QUERIES_FILE, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
    queries = []
    for i, q in enumerate(lines, start=1):
        bucket = classify_bucket(q)
        queries.append({"id": i, "query": q, "bucket": bucket})
    return queries


def navigate_to_home(page):
    """Navigate to app home and wait for the search input to be ready."""
    page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
    page.wait_for_timeout(3000)
    # Re-check for Okta in case session expired mid-run
    if "okta" in page.url.lower():
        handle_okta_login(page)
        page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
        page.wait_for_timeout(5000)
    # Click the Home button to reset to the main chat view
    home_btn = page.query_selector('button:has-text("Home")')
    if home_btn and home_btn.is_visible():
        home_btn.click()
        page.wait_for_timeout(2000)


def submit_query(page, query_text: str):
    """Type a query into the search input and submit it."""
    search_input = page.wait_for_selector(
        'input[placeholder="Ask me anything about your data..."]',
        state="visible",
        timeout=TIMEOUT_MS,
    )
    search_input.click()
    search_input.fill("")
    search_input.fill(query_text)
    page.wait_for_timeout(500)
    page.keyboard.press("Enter")


LOADING_INDICATORS = [
    "Analyzing results",
    "Fetching data",
    "Understanding your question",
    "Determining what data to fetch",
    "Identifying applications",
    "Loading",
    "Processing",
    "Generating",
    "Please wait",
]


def is_still_loading(text: str) -> bool:
    """Check if the page text contains any loading indicator."""
    lower = text.lower()
    for indicator in LOADING_INDICATORS:
        if indicator.lower() in lower:
            return True
    return False


def wait_for_ai_summary(page) -> str:
    """
    Poll the left panel until the AI summary finishes loading.
    The AI goes through phases: Understanding -> Fetching -> Analyzing -> Done.
    Returns the summary text once all loading indicators disappear.
    """
    elapsed = 0
    last_status = ""

    while elapsed < AI_SUMMARY_MAX_WAIT:
        page.wait_for_timeout(AI_SUMMARY_POLL_INTERVAL)
        elapsed += AI_SUMMARY_POLL_INTERVAL

        # Grab the current text from the left panel / Data Insights area
        panel_text = page.evaluate("""() => {
            // Get the main content area text
            const main = document.querySelector('main');
            if (!main) return '';

            // Try to find the Data Insights section specifically
            const allDivs = [...main.querySelectorAll('div')];
            for (const div of allDivs) {
                const inner = div.innerText || '';
                if (inner.includes('Data Insights') &&
                    inner.length > 50 &&
                    inner.length < 10000 &&
                    div.offsetParent !== null) {
                    // Check this isn't a top-level wrapper that includes Visualization
                    if (!inner.includes('Application Information') &&
                        !inner.includes('Code Quality Trends')) {
                        return inner;
                    }
                }
            }

            // Fallback: get all text from main
            return main.innerText || '';
        }""")

        if is_still_loading(panel_text):
            # Extract which phase we're in for logging
            for indicator in LOADING_INDICATORS:
                if indicator.lower() in panel_text.lower():
                    if indicator != last_status:
                        print(f"    [{elapsed // 1000}s] {indicator}...")
                        last_status = indicator
                    break
            continue

        # Not loading anymore — check if we have real content
        # Real content should be significantly longer than just headers
        if len(panel_text) > 250:
            print(f"    [{elapsed // 1000}s] AI summary complete.")
            return panel_text.strip()

        # Very short text, might still be transitioning
        if elapsed < 15_000:
            continue

        # After 15s with short text, accept what we have
        print(f"    [{elapsed // 1000}s] Summary seems short ({len(panel_text)} chars), capturing anyway.")
        return panel_text.strip()

    # Timeout — return whatever we have
    print(f"    [{elapsed // 1000}s] Timeout reached. Capturing current state.")
    return page.evaluate("""() => {
        const main = document.querySelector('main');
        return main ? main.innerText : '';
    }""").strip()


def extract_visualization_text(page) -> str:
    """Extract text from the right-side visualization/metric panel."""
    return page.evaluate("""() => {
        const parts = [];

        // Application Information card
        const allDivs = [...document.querySelectorAll('div')];
        for (const div of allDivs) {
            const text = div.textContent || '';
            if (text.includes('Application Information') &&
                div.offsetParent !== null &&
                text.length < 3000) {
                parts.push(div.innerText);
                break;
            }
        }

        // Metric values (the score spans in the right panel)
        const metricSpans = document.querySelectorAll('span[class*="sc-eEVuZf"]');
        for (const span of metricSpans) {
            if (span.offsetParent !== null && span.textContent.trim()) {
                parts.push(span.textContent.trim());
            }
        }

        // Also grab any recharts data
        const legendItems = document.querySelectorAll('.recharts-legend-wrapper');
        for (const item of legendItems) {
            if (item.offsetParent !== null) {
                parts.push(item.innerText);
            }
        }

        // Get the full visualization panel text as fallback
        for (const div of allDivs) {
            const text = div.textContent || '';
            if ((text.includes('Code Quality Metrics') ||
                 text.includes('Vulnerability') ||
                 text.includes('Code Coverage')) &&
                div.offsetParent !== null &&
                text.length > 50 && text.length < 3000) {
                parts.push(div.innerText);
                break;
            }
        }

        return [...new Set(parts)].join('\\n---\\n');
    }""").strip()


# ---------------------------------------------------------------------------
# Audit Protocol — Chain-of-Thought Validation Engine
# ---------------------------------------------------------------------------

# Sentiment keyword dictionaries
POSITIVE_WORDS = {
    "high", "good", "strong", "excellent", "healthy", "improved", "stable",
    "robust", "solid", "well", "better", "best", "optimal", "favorable",
    "positive", "increasing", "increased", "growth", "up", "above",
    "exceeds", "exceeding", "outperforms", "adequate", "sufficient",
    "clean", "secure", "safe", "minimal", "low risk", "no issues",
    "compliant", "maintained", "consistent", "reliable", "satisfactory",
}

NEGATIVE_WORDS = {
    "low", "poor", "weak", "critical", "bad", "degraded", "declining",
    "decreased", "failing", "failure", "risk", "concern", "issue",
    "vulnerability", "vulnerabilities", "debt", "warning", "danger",
    "below", "under", "insufficient", "inadequate", "unstable",
    "regression", "dropped", "drop", "worse", "worst", "alarming",
    "significant risk", "high risk", "severe", "problematic", "negative",
}

# Thresholds for semantic sanity checks
QUALITY_THRESHOLDS = {
    "coverage": {"high": 80, "good": 70, "adequate": 60},
    "quality": {"high": 80, "good": 70, "adequate": 60},
    "maintainability": {"high": 80, "good": 70, "adequate": 60},
    "reliability": {"high": 90, "good": 80, "adequate": 70},
    "security": {"high": 90, "good": 80, "adequate": 70},
    "default": {"high": 80, "good": 70, "adequate": 60},
}


def extract_claims(summary_text: str) -> list[dict]:
    """
    Step 1: Extract every claim/insight from the AI summary as a separate point.
    Each claim is a sentence that makes an assertion about the data.
    Returns list of: {text, sentiment, numbers, keywords}
    """
    # Split into sentences (handle bullet points, newlines, periods)
    raw_sentences = re.split(r'(?<=[.!?])\s+|[\n•●▪►✓✗⚠🔴🟢🟡❌⬆⬇→]|\d+\.\s+', summary_text)

    claims = []
    for sentence in raw_sentences:
        sentence = sentence.strip()
        # Skip empty, too short, or header-only lines
        if len(sentence) < 15:
            continue
        # Skip pure table rows (mostly numbers/pipes)
        if sentence.count('|') > 2 or sentence.count('\t') > 3:
            continue

        # Detect sentiment
        lower = sentence.lower()
        pos_hits = [w for w in POSITIVE_WORDS if w in lower]
        neg_hits = [w for w in NEGATIVE_WORDS if w in lower]

        if len(pos_hits) > len(neg_hits):
            sentiment = "POSITIVE"
        elif len(neg_hits) > len(pos_hits):
            sentiment = "NEGATIVE"
        else:
            sentiment = "NEUTRAL"

        # Extract numbers with their context
        number_matches = re.findall(
            r'([\w\s]{0,20}?)\s*([\d,]+\.?\d*)\s*(%?)', sentence
        )
        numbers = []
        for context, value, pct in number_matches:
            val_str = value.replace(",", "")
            try:
                num = float(val_str)
            except ValueError:
                continue
            numbers.append({
                "value": num,
                "is_percentage": pct == "%",
                "context": context.strip().lower(),
            })

        claims.append({
            "text": sentence,
            "sentiment": sentiment,
            "positive_words": pos_hits,
            "negative_words": neg_hits,
            "numbers": numbers,
        })

    return claims


def extract_evidence(metrics_text: str) -> list[dict]:
    """
    Step 1b: Extract every raw number and its label from the metric cards.
    Returns list of: {label, value, is_percentage, raw_text}
    """
    evidence = []

    # Pattern 1: "Label: Value%" or "Label: Value"
    labeled = re.findall(
        r'([A-Za-z][\w\s/&-]{2,30}?)[\s:]+(\d[\d,.]*)\s*(%?)',
        metrics_text,
    )
    for label, value, pct in labeled:
        val_str = value.replace(",", "")
        try:
            num = float(val_str)
        except ValueError:
            continue
        evidence.append({
            "label": label.strip(),
            "value": num,
            "is_percentage": pct == "%",
            "raw_text": f"{label.strip()}: {value}{pct}",
        })

    # Pattern 2: Standalone percentage values
    standalone_pcts = re.findall(r'(?<!\d)([\d,.]+)%', metrics_text)
    for val_str in standalone_pcts:
        try:
            num = float(val_str.replace(",", ""))
        except ValueError:
            continue
        # Avoid duplicates
        if not any(e["value"] == num and e["is_percentage"] for e in evidence):
            evidence.append({
                "label": "Unlabeled Metric",
                "value": num,
                "is_percentage": True,
                "raw_text": f"{val_str}%",
            })

    # Pattern 3: Vulnerability counts (e.g., "Critical\n5" or "Critical 5")
    vuln_patterns = re.findall(
        r'(Critical|High|Medium|Low|Info)\w*[\s:]+(\d+)',
        metrics_text,
        re.IGNORECASE,
    )
    for severity, count in vuln_patterns:
        try:
            num = int(count)
        except ValueError:
            continue
        if not any(e["label"].lower() == severity.lower() and e["value"] == num for e in evidence):
            evidence.append({
                "label": f"{severity.title()} Vulnerabilities",
                "value": num,
                "is_percentage": False,
                "raw_text": f"{severity}: {count}",
            })

    return evidence


def get_threshold_for_topic(claim_text: str) -> dict:
    """Pick the right threshold dictionary based on what the claim is about."""
    lower = claim_text.lower()
    for topic, thresholds in QUALITY_THRESHOLDS.items():
        if topic in lower:
            return thresholds
    return QUALITY_THRESHOLDS["default"]


def run_contradiction_matrix(claims: list[dict], evidence: list[dict]) -> list[dict]:
    """
    Step 2: The Contradiction Matrix.
    For every claim, perform a sanity check against the evidence.
    Returns a list of audit findings, each with CLAIM, EVIDENCE, VERDICT.
    """
    findings = []

    # Build a quick lookup of evidence values
    all_evidence_values = {e["value"] for e in evidence}
    vuln_evidence = {
        e["label"].lower(): e["value"]
        for e in evidence
        if "vulnerab" in e["label"].lower() or e["label"].lower() in ("critical", "high", "medium", "low")
    }

    for claim in claims:
        claim_text = claim["text"]
        sentiment = claim["sentiment"]
        thresholds = get_threshold_for_topic(claim_text)

        # --- Check 1: Qualitative word vs quantitative value ---
        # If claim says "high" but related metric is low, flag it
        lower_claim = claim_text.lower()

        for quality_word in ["high", "good", "strong", "excellent", "robust", "healthy"]:
            if quality_word not in lower_claim:
                continue

            # Find the most relevant percentage in the claim
            for num_info in claim["numbers"]:
                if num_info["is_percentage"] and num_info["value"] < thresholds.get("high", 80):
                    findings.append({
                        "claim": claim_text,
                        "evidence": f"Metric value: {num_info['value']}%",
                        "verdict": "DEFECT",
                        "reasoning": (
                            f"Contradiction. Summary says '{quality_word}' but the "
                            f"associated value is {num_info['value']}%, which is below "
                            f"the {thresholds.get('high', 80)}% threshold for '{quality_word}'."
                        ),
                    })
                    break

            # Also check against metric card evidence
            for ev in evidence:
                if not ev["is_percentage"]:
                    continue
                # Check if this evidence relates to the same topic
                ev_label_lower = ev["label"].lower()
                claim_topics = re.findall(
                    r'(coverage|quality|maintainability|reliability|security|vulnerability)',
                    lower_claim,
                )
                for topic in claim_topics:
                    if topic in ev_label_lower and ev["value"] < thresholds.get("high", 80):
                        findings.append({
                            "claim": claim_text,
                            "evidence": f"{ev['raw_text']}",
                            "verdict": "DEFECT",
                            "reasoning": (
                                f"Contradiction. Summary describes {topic} as '{quality_word}' "
                                f"but metric card shows {ev['raw_text']}, which is below "
                                f"the {thresholds.get('high', 80)}% threshold."
                            ),
                        })
                        break

        # --- Check 2: "Low"/"no"/"zero" claims vs actual counts ---
        for safe_word in ["low", "minimal", "no ", "zero", "clean", "secure", "safe", "no issues"]:
            if safe_word not in lower_claim:
                continue

            # Check vulnerability counts in evidence
            for sev_key, sev_count in vuln_evidence.items():
                if sev_count > 0 and ("critical" in sev_key or "high" in sev_key):
                    if "vulnerab" in lower_claim or "security" in lower_claim or "risk" in lower_claim:
                        findings.append({
                            "claim": claim_text,
                            "evidence": f"{sev_key.title()}: {int(sev_count)}",
                            "verdict": "DEFECT",
                            "reasoning": (
                                f"Contradiction. Summary claims '{safe_word.strip()}' "
                                f"risk/vulnerabilities but metric card shows "
                                f"{int(sev_count)} {sev_key.title()} issues."
                            ),
                        })

        # --- Check 3: "Decreased"/"improved" vs trend direction ---
        for trend_word in ["decreased", "declining", "dropped", "reduced", "improved", "increasing", "increased", "growth"]:
            if trend_word not in lower_claim:
                continue

            # Check if the claim references specific numbers that show the opposite
            claim_nums = [n["value"] for n in claim["numbers"]]
            if len(claim_nums) >= 2:
                # If "decreased" but second number > first, or "increased" but second < first
                is_down_word = trend_word in ("decreased", "declining", "dropped", "reduced")
                if is_down_word and claim_nums[-1] > claim_nums[0]:
                    findings.append({
                        "claim": claim_text,
                        "evidence": f"Values in claim: {claim_nums}",
                        "verdict": "DEFECT",
                        "reasoning": (
                            f"Contradiction. Summary says '{trend_word}' but the numbers "
                            f"in the same sentence show {claim_nums[0]} → {claim_nums[-1]}, "
                            f"which is an increase, not a decrease."
                        ),
                    })
                is_up_word = trend_word in ("improved", "increasing", "increased", "growth")
                if is_up_word and claim_nums[-1] < claim_nums[0]:
                    findings.append({
                        "claim": claim_text,
                        "evidence": f"Values in claim: {claim_nums}",
                        "verdict": "DEFECT",
                        "reasoning": (
                            f"Contradiction. Summary says '{trend_word}' but the numbers "
                            f"in the same sentence show {claim_nums[0]} → {claim_nums[-1]}, "
                            f"which is a decrease, not an improvement."
                        ),
                    })

        # --- Check 4: Sentiment vs vulnerability status ---
        if sentiment == "POSITIVE" and (
            "vulnerab" in lower_claim or "security" in lower_claim
        ):
            critical_count = vuln_evidence.get("critical vulnerabilities", 0)
            high_count = vuln_evidence.get("high vulnerabilities", 0)
            total_severe = critical_count + high_count
            if total_severe > 0:
                findings.append({
                    "claim": claim_text,
                    "evidence": f"Critical: {int(critical_count)}, High: {int(high_count)}",
                    "verdict": "DEFECT",
                    "reasoning": (
                        f"Sentiment mismatch. Summary has positive tone about "
                        f"security/vulnerabilities but metric cards show "
                        f"{int(total_severe)} critical+high vulnerabilities."
                    ),
                })

        # --- Check 5: Numbers in summary not found in metrics ---
        for num_info in claim["numbers"]:
            val = num_info["value"]
            # Skip very small numbers (likely indices, IDs, list numbers)
            if val < 1 or val == int(val) and val < 5:
                continue
            if val not in all_evidence_values:
                findings.append({
                    "claim": claim_text,
                    "evidence": "Value not found in any metric card.",
                    "verdict": "WARNING",
                    "reasoning": (
                        f"Unverifiable. Summary cites {val}{'%' if num_info['is_percentage'] else ''} "
                        f"but this value does not appear in the visible metric cards. "
                        f"May be sourced from underlying data not shown in the dashboard."
                    ),
                })

    # --- If no findings at all, mark as Pass ---
    if not findings:
        findings.append({
            "claim": "(All claims checked)",
            "evidence": "(All metrics reviewed)",
            "verdict": "PASS",
            "reasoning": "No contradictions found. All summary claims are consistent with metric card data.",
        })

    return findings


def format_reasoning_log(findings: list[dict]) -> str:
    """
    Step 3: Format findings into a human-readable reasoning log.
    """
    lines = []
    for i, f in enumerate(findings, 1):
        lines.append(f"--- Finding #{i} ---")
        lines.append(f"[CLAIM]: {f['claim']}")
        lines.append(f"[EVIDENCE]: {f['evidence']}")
        lines.append(f"[VERDICT]: {f['verdict']} - {f['reasoning']}")
        lines.append("")
    return "\n".join(lines)


def audit_summary_vs_metrics(summary_text: str, metrics_text: str) -> dict:
    """
    Main audit function — Chain-of-Thought validation.
    Replaces the old compare_summary_to_metrics().

    Returns:
        status: 'Pass' | 'Defect' | 'Warning'
        claims_extracted: int
        evidence_extracted: int
        defect_count: int
        warning_count: int
        reasoning_log: str (full CLAIM/EVIDENCE/VERDICT log)
        findings: list[dict] (raw findings for structured access)
    """
    if not summary_text.strip() and not metrics_text.strip():
        return {
            "status": "Error",
            "claims_extracted": 0,
            "evidence_extracted": 0,
            "defect_count": 0,
            "warning_count": 0,
            "reasoning_log": "No data captured from either panel.",
            "findings": [],
        }

    # Step 1: Extract claims and evidence
    claims = extract_claims(summary_text)
    evidence = extract_evidence(metrics_text)

    # Step 2: Run the contradiction matrix
    findings = run_contradiction_matrix(claims, evidence)

    # Step 3: Determine overall status
    defect_count = sum(1 for f in findings if f["verdict"] == "DEFECT")
    warning_count = sum(1 for f in findings if f["verdict"] == "WARNING")

    if defect_count > 0:
        status = "Defect"
    elif warning_count > 0:
        status = "Warning"
    else:
        status = "Pass"

    # Step 4: Format the reasoning log
    reasoning_log = format_reasoning_log(findings)

    return {
        "status": status,
        "claims_extracted": len(claims),
        "evidence_extracted": len(evidence),
        "defect_count": defect_count,
        "warning_count": warning_count,
        "reasoning_log": reasoning_log,
        "findings": findings,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def run_validation():
    """Main validation loop."""
    queries = load_queries()
    results = []

    print(f"Loaded {len(queries)} queries from {QUERIES_FILE}")
    print(f"Target app: {APP_URL}")
    print("-" * 60)

    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(SESSION_DIR),
            headless=False,
            slow_mo=300,
            viewport={"width": 1920, "height": 1080},
        )

        page = context.pages[0] if context.pages else context.new_page()

        # Initial navigation and login
        page.goto(APP_URL, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
        page.wait_for_timeout(3000)
        handle_okta_login(page)

        # Ensure we're on the app
        if "example.internal" not in page.url:
            page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
            page.wait_for_timeout(5000)

        print(f"App ready at: {page.url}")

        for idx, query_obj in enumerate(queries, start=1):
            query_id = query_obj.get("id", idx)
            query_text = query_obj["query"]
            bucket = query_obj.get("bucket", "General")
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            print(f"\n[{idx}/{len(queries)}] [{bucket}] Query: {query_text}")

            # Create bucket-specific evidence folder
            bucket_evidence_dir = EVIDENCE_DIR / bucket
            bucket_evidence_dir.mkdir(parents=True, exist_ok=True)

            row = {
                "Query ID": query_id,
                "Bucket": bucket,
                "Query": query_text,
                "Timestamp": timestamp,
                "AI Summary Text": "",
                "Metric Cards Text": "",
                "Claims Extracted": 0,
                "Evidence Extracted": 0,
                "Defects Found": 0,
                "Warnings Found": 0,
                "Status": "Error",
                "Reasoning Log": "",
                "Screenshot": "",
                "Has Threat": False,
            }

            max_retries = 2
            for attempt in range(max_retries + 1):
                try:
                    # Navigate to home for a fresh query
                    navigate_to_home(page)

                    # Submit the query
                    submit_query(page, query_text)
                    print("  Query submitted. Waiting for AI summary...")

                    # Wait for AI summary to finish
                    summary_text = wait_for_ai_summary(page)

                    # Check for client error / HTTP error in the response
                    page_text = page.evaluate("() => document.body.innerText || ''")
                    has_client_error = any(
                        err in page_text.lower()
                        for err in ["client error", "http error", "status: 4", "status: 5", "error 4", "error 5", "something went wrong"]
                    )
                    if has_client_error and attempt < max_retries:
                        print(f"  Client error detected. Refreshing and retrying (attempt {attempt + 2})...")
                        page.reload(wait_until="networkidle", timeout=30000)
                        page.wait_for_timeout(3000)
                        # Re-check for Okta login
                        if "okta" in page.url.lower():
                            print("  Re-authenticating with Okta...")
                            handle_okta_login(page)
                            page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
                            page.wait_for_timeout(5000)
                        continue  # retry the query

                    row["AI Summary Text"] = summary_text
                    print(f"  AI summary captured ({len(summary_text)} chars)")

                    # Wait for right-side visualization panel to fully render
                    print("  Waiting for visualization panel to load...")
                    try:
                        page.wait_for_load_state("networkidle", timeout=20000)
                    except Exception:
                        pass
                    # Extra wait for security/heavy-chart buckets
                    if bucket in SLOW_BUCKETS:
                        print(f"  [{bucket}] Extra wait for security graphs...")
                        page.wait_for_timeout(8000)
                    else:
                        page.wait_for_timeout(5000)

                    # Extract visualization / metric card text
                    print("  Extracting metric card data...")
                    metrics_text = extract_visualization_text(page)
                    row["Metric Cards Text"] = metrics_text
                    print(f"  Metrics captured ({len(metrics_text)} chars)")

                    # Detect threat keywords in the captured text
                    combined_text_lower = (summary_text + " " + metrics_text).lower()
                    row["Has Threat"] = any(kw in combined_text_lower for kw in THREAT_KEYWORDS)
                    if row["Has Threat"]:
                        print(f"  *** THREAT DETECTED in {bucket} response ***")

                    # Take multiple screenshots — scroll left and right panels independently
                    ts_str = datetime.now().strftime('%Y%m%d_%H%M%S')
                    shot_names = []
                    part_num = 0

                    # Reset all scrolls to top
                    page.evaluate("""() => {
                        window.scrollTo(0, 0);
                        document.querySelectorAll('*').forEach(el => { el.scrollTop = 0; });
                    }""")
                    page.wait_for_timeout(500)

                    # 1. Initial viewport (both panels at top)
                    part_num += 1
                    shot_name = f"query_{query_id}_part{part_num}_{ts_str}.png"
                    page.screenshot(path=str(bucket_evidence_dir / shot_name))
                    shot_names.append(f"{bucket}/{shot_name}")

                    # 2. Discover scrollable panels — deduplicate nested ones
                    scroll_panels = page.evaluate("""() => {
                        const raw = [];
                        const candidates = document.querySelectorAll('div, section, main, aside');
                        for (const el of candidates) {
                            const style = window.getComputedStyle(el);
                            const ov = style.overflowY;
                            if ((ov === 'auto' || ov === 'scroll' || ov === 'overlay') &&
                                el.scrollHeight > el.clientHeight + 50 &&
                                el.clientHeight >= 100 &&
                                el.offsetParent !== null) {
                                const rect = el.getBoundingClientRect();
                                raw.push({ el, rect, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight });
                            }
                        }
                        const midX = window.innerWidth / 2;
                        const filtered = [];
                        for (let i = 0; i < raw.length; i++) {
                            const a = raw[i];
                            const aSide = (a.rect.left + a.rect.width / 2) < midX ? 'L' : 'R';
                            let dominated = false;
                            for (let j = 0; j < raw.length; j++) {
                                if (i === j) continue;
                                const b = raw[j];
                                const bSide = (b.rect.left + b.rect.width / 2) < midX ? 'L' : 'R';
                                if (aSide === bSide && b.el.contains(a.el) && b.el !== a.el) {
                                    dominated = true; break;
                                }
                            }
                            if (!dominated) filtered.push(a);
                        }
                        const results = [];
                        for (let i = 0; i < filtered.length; i++) {
                            const p = filtered[i];
                            const id = 'sp_' + i;
                            p.el.setAttribute('data-scroll-id', id);
                            results.push({
                                id, scrollHeight: p.scrollHeight, clientHeight: p.clientHeight,
                                side: (p.rect.left + p.rect.width / 2) < midX ? 'LEFT' : 'RIGHT',
                            });
                        }
                        return results;
                    }""")

                    # 3. Scroll each panel independently — reset others before each
                    for panel in scroll_panels:
                        panel_id = panel["id"]
                        remaining = panel["scrollHeight"] - panel["clientHeight"]
                        step_size = panel["clientHeight"]
                        steps = max(1, -(-remaining // step_size))

                        page.evaluate("""() => {
                            document.querySelectorAll('[data-scroll-id]').forEach(el => { el.scrollTop = 0; });
                        }""")
                        page.wait_for_timeout(300)

                        for step in range(1, steps + 1):
                            page.evaluate(f"""() => {{
                                const el = document.querySelector('[data-scroll-id="{panel_id}"]');
                                if (el) el.scrollTop = {step * step_size};
                            }}""")
                            page.wait_for_timeout(500)

                            part_num += 1
                            shot_name = f"query_{query_id}_part{part_num}_{ts_str}.png"
                            page.screenshot(path=str(bucket_evidence_dir / shot_name))
                            shot_names.append(f"{bucket}/{shot_name}")

                    # 4. Reset
                    page.evaluate("""() => {
                        window.scrollTo(0, 0);
                        document.querySelectorAll('[data-scroll-id]').forEach(el => {
                            el.scrollTop = 0;
                            el.removeAttribute('data-scroll-id');
                        });
                    }""")

                    row["Screenshot"] = " | ".join(shot_names)
                    print(f"  Screenshots: {part_num} parts captured (panels: {len(scroll_panels)})")

                    # Run Chain-of-Thought Audit
                    print("  Running audit protocol...")
                    audit = audit_summary_vs_metrics(summary_text, metrics_text)
                    row["Claims Extracted"] = audit["claims_extracted"]
                    row["Evidence Extracted"] = audit["evidence_extracted"]
                    row["Defects Found"] = audit["defect_count"]
                    row["Warnings Found"] = audit["warning_count"]
                    row["Status"] = audit["status"]
                    row["Reasoning Log"] = audit["reasoning_log"]

                    # Print summary to console
                    print(f"  Claims: {audit['claims_extracted']} | Evidence: {audit['evidence_extracted']}")
                    print(f"  Result: {audit['status']} ({audit['defect_count']} defects, {audit['warning_count']} warnings)")
                    if audit["defect_count"] > 0:
                        for f in audit["findings"]:
                            if f["verdict"] == "DEFECT":
                                print(f"    DEFECT: {f['reasoning'][:120]}...")
                    break  # success, no retry needed

                except PlaywrightTimeout as e:
                    if attempt < max_retries:
                        print(f"  Timeout on attempt {attempt + 1}. Refreshing and retrying...")
                        try:
                            page.reload(wait_until="networkidle", timeout=30000)
                            page.wait_for_timeout(3000)
                            if "okta" in page.url.lower():
                                handle_okta_login(page)
                                page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
                                page.wait_for_timeout(5000)
                        except Exception:
                            pass
                        continue
                    row["Status"] = "Error"
                    row["Reasoning Log"] = f"Timeout after {max_retries + 1} attempts: {e}"
                    print(f"  ERROR: Timeout after retries - {e}")
                    try:
                        err_name = f"error_q{query_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                        page.screenshot(path=str(EVIDENCE_DIR / err_name))
                        row["Screenshot"] = err_name
                    except Exception:
                        pass

                except Exception as e:
                    if attempt < max_retries:
                        print(f"  Error on attempt {attempt + 1}: {e}. Retrying...")
                        try:
                            page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
                            page.wait_for_timeout(3000)
                            if "okta" in page.url.lower():
                                handle_okta_login(page)
                                page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
                                page.wait_for_timeout(5000)
                        except Exception:
                            pass
                        continue
                    row["Status"] = "Error"
                    row["Reasoning Log"] = f"Unexpected error after retries: {e}"
                    print(f"  ERROR: {e}")

            results.append(row)

        context.close()

    # ---- Write Excel Report ----
    df = pd.DataFrame(results)

    # Column order for the report
    column_order = [
        "Query ID", "Bucket", "Query", "Timestamp", "Status",
        "Has Threat", "Defects Found", "Warnings Found",
        "Claims Extracted", "Evidence Extracted",
        "Reasoning Log",
        "AI Summary Text", "Metric Cards Text",
        "Screenshot",
    ]
    df = df[[c for c in column_order if c in df.columns]]

    with pd.ExcelWriter(str(REPORT_FILE), engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Audit Results")
        ws = writer.sheets["Audit Results"]

        # Auto-fit column widths (capped)
        for col_idx, column in enumerate(df.columns, start=1):
            if column in ("Reasoning Log", "AI Summary Text", "Metric Cards Text"):
                ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = 80
            else:
                max_len = max(
                    len(str(column)),
                    df[column].astype(str).str.len().max() if len(df) > 0 else 0,
                )
                ws.column_dimensions[
                    ws.cell(row=1, column=col_idx).column_letter
                ].width = min(max_len + 2, 40)

        # Enable text wrapping on the reasoning log column
        from openpyxl.styles import Alignment
        reasoning_col_idx = list(df.columns).index("Reasoning Log") + 1
        for row_num in range(2, len(df) + 2):
            ws.cell(row=row_num, column=reasoning_col_idx).alignment = Alignment(
                wrap_text=True, vertical="top"
            )

    # ---- Print Summary ----
    total_defects = df["Defects Found"].sum() if "Defects Found" in df.columns else 0
    total_warnings = df["Warnings Found"].sum() if "Warnings Found" in df.columns else 0

    print("\n" + "=" * 60)
    print(f"EXCEL REPORT: {REPORT_FILE}")
    print(f"Total queries: {len(results)}")
    print(f"  Pass:    {sum(1 for r in results if r['Status'] == 'Pass')}")
    print(f"  Defect:  {sum(1 for r in results if r['Status'] == 'Defect')}")
    print(f"  Warning: {sum(1 for r in results if r['Status'] == 'Warning')}")
    print(f"  Error:   {sum(1 for r in results if r['Status'] == 'Error')}")
    print(f"  Total individual defects: {total_defects}")
    print(f"  Total individual warnings: {total_warnings}")
    print("=" * 60)

    # ---- Generate HTML Report ----
    try:
        from generate_html_report import generate_html_report
        generate_html_report(results, str(HTML_REPORT_FILE))
        print(f"HTML REPORT:  {HTML_REPORT_FILE}")
    except Exception as e:
        print(f"HTML report generation failed: {e}")


if __name__ == "__main__":
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    run_validation()
