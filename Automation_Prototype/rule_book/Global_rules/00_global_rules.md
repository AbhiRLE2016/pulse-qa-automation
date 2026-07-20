# Global Rules — Apply to Every Audit Run

These rules are **universal**. They apply regardless of tool (Sonarqube, Jira, Datadog, etc.) and regardless of environment (QA1, QA2, PROD).

---

## G1. Screenshots are the source of truth
- Always verify flagged entries by **looking at the screenshot first**, before trusting the extracted text.
- The validator's text extraction can fail because of timing — the page text snapshot might happen 100ms before a metric loads.
- For "Intent Differs" verdicts, **read both AI summaries and look at both screenshots** before concluding it is a real difference.

## G2. Wait for the response to fully load before screenshotting
- Poll the left-panel for `Analyzing results…`, `Fetching data…`, `Understanding your question…`, `Processing…`, `Loading…`, `Determining what data to fetch…`.
- Default max wait: **2 min** (`AI_SUMMARY_MAX_WAIT = 120_000ms`).
- Re-run wait: **3 min** (`AI_SUMMARY_MAX_WAIT = 180_000ms`).
- For "slow buckets" — SentinelOne, Umbrella, Snyk, Vulnerabilities, Silverfort — add an extra **8s cushion** after the AI summary completes, so heavy charts have time to render before the screenshot fires.

## G3. Multi-scroll capture, not single viewport
- Take the initial viewport screenshot first.
- Then auto-detect every scrollable panel (`overflowY: auto/scroll/overlay` and `scrollHeight > clientHeight + 50`).
- Deduplicate nested scrollers within the same side (left or right).
- Scroll each panel one viewport at a time, screenshotting at every step.
- Naming: `query_{ID}_part{N}_{ts}.png`. Part 1 is always the initial viewport.

## G4. Client error → refresh + retry
- See [`Client_error/Client_error.md`](Client_error/Client_error.md).
- Detect with: `client error`, `http error`, `status: 4`, `status: 5`, `error 4`, `error 5`, `something went wrong` (case-insensitive, in `document.body.innerText`).
- Refresh the page, re-run Okta if the session expired, retry the query. Max 3 retries.
- If client error persists past 3 attempts → record `Status = Error`, move on. Do **not** delete prior progress.

## G5. Resume from progress, never delete on failure
- Smoke runs auto-resume from `_progress.xlsx`. If a run dies mid-way, just relaunch — do **not** wipe `runs/`, `evidence/`, or `reports/` folders.
- Failed runs leave partial screenshots; the resume logic skips queries that already succeeded.
- See [`04_resume_on_failure.md`](04_resume_on_failure.md).

## G6. Operate autonomously
- Don't stop to ask permission for routine actions: re-running a stuck query, regenerating a report, consolidating outputs into the global folder.
- **Do** ask before destructive or scope-changing actions: deleting evidence folders, force-pushing, dropping data, hitting unfamiliar endpoints.

## G7. Audit existing screenshots before re-capturing
- For QA2 audits, check the existing regression PNGs first — the smoke run may already have captured what's needed. Don't re-run live capture if files already exist for that date.

## G8. Threat-keyword detection is advisory, not authoritative
- Threat keywords (`threat`, `infection`, `malware`, `block`, `ransomware`, …) trigger a red highlight in the HTML report.
- They are also factored into cross-env verdicts (a threat-flag mismatch contributes a "diff").
- **However:** common false positives include the word `block` in firewall/DNS contexts (Umbrella, Statuspage). When a query has a `Threat keyword` mismatch as its *only* difference, double-check the actual response content before flagging it as a real intent difference.

## G9. "Not Configured" and "No access" are responses, not failures
- A response like `Status: ⚙️ Not Configured` means the app doesn't have the integration set up.
- A response like `I'm sorry, but your current role does not have access to <tool>` is an RBAC denial — it's the system telling you the user doesn't have permission.
- Neither is a Defect or Error. Treat both as `Both Not Configured` (cross-env) or "neutral" verdicts.

## G10. Dashboard placeholder is the response, not a stuck load
- Queries like `Umbrella dashboard`, `SentinelOne dashboard`, `Silverfort dashboard`, `show me the overall sprint dashboard` deliberately respond with:
  > 📊 Your <Tool> dashboard visualization is loading on the right panel. It contains detailed metrics, charts, and data tables for your request. Please refer to the dashboard cards on the right for comprehensive insights.
- **This is the actual final response**, not a transient loading state. The right-side dashboard *is* the data; the left side is just a pointer.
- Do **not** re-run these queries thinking they are stuck. PROD and QA2 both show the same placeholder.

## G11. UTF-8 console
- All scripts must `sys.stdout.reconfigure(encoding="utf-8", errors="replace")` at the top — required for emoji rendering on Windows.

## G12. Date stamping is `DD-MM-YYYY`
- Folders, filenames, and CLI args use `DD-MM-YYYY` (e.g., `06-05-2026`). Never `YYYY-MM-DD` for user-facing paths.

## G13. Per-OS filters via UI dropdown, not text query
- For Umbrella + SentinelOne, when slicing by OS (Windows / macOS / Linux), submit ONE query and then click the OS dropdown UI per filter. Do **not** issue four separate queries with `for Windows / macOS / Linux` text.

## G14. Vulnerability filters via UI, not text query
- For Vulnerabilities queries, submit ONE query then iterate Platform/Severity/Aging dropdowns + Go button. Do **not** craft separate text queries for each filter combination.

---

See also:
- [`01_screenshot_capture.md`](01_screenshot_capture.md)
- [`02_response_loading.md`](02_response_loading.md)
- [`03_session_management.md`](03_session_management.md)
- [`04_resume_on_failure.md`](04_resume_on_failure.md)
- [`05_threat_detection.md`](05_threat_detection.md)
- [`Client_error/Client_error.md`](Client_error/Client_error.md)
