# Master Rule Book — Annotet Pulse Automation Workspace

> **Purpose:** A single source of truth for how every audit, smoke test, and cross-environment comparison is run, verified, and reported in this workspace.

**Target Application:** Annotet Pulse — AI-powered dashboard for quality / defects / incidents / vulnerabilities insights.

**Environments:**
| Env  | URL                                          | Session dir            | Auth                                        |
|------|----------------------------------------------|------------------------|---------------------------------------------|
| QA1  | `https://pulse.example.internal`      | `session_data/`        | Okta SSO (creds in root `.env`)             |
| QA2  | `https://pulse.example.internal`      | `session_data_qa2/`    | Okta SSO (creds in root `.env`)             |
| PROD | `https://pulse.example.internal`          | `session_data_prod/`   | Okta SSO — `<REDACTED:APP_USERNAME>`        |

---

## How to Read This Rule Book

1. **Start here** (`MASTER_RULEBOOK.md`) for the workspace-wide playbook.
2. **`Global_rules/`** — rules that apply to every audit run, every tool, every environment.
3. **`<Tool>/`** — per-tool verification rules (Sonarqube, Jira, Datadog, etc.).
4. **`Cross_Environment/`** — rules for comparing QA1 vs QA2 vs PROD.
5. **`Smoke_Test/`** — rules specific to the daily smoke-test runner.

When in doubt, **global rules override tool rules** unless the tool rule explicitly carves out an exception.

---

## The 10-Bucket Smoke Test

Each smoke run hits ~40 queries spread across 10 tool buckets:

| Bucket            | Tools backing it                                         | Typical query patterns                                            |
|-------------------|----------------------------------------------------------|-------------------------------------------------------------------|
| Sonarqube         | SonarQube                                                | `Code quality / coverage / maintainability / reliability for X`   |
| Jira              | Jira                                                     | `Functional quality posture for X`, `Defects for X`, `Compare …`  |
| Datadog           | Datadog APM/RUM                                          | `Latency times for X`, `Page load times for X`                    |
| Statuspage        | Statuspage / OpsGenie / Site24x7 / ServiceNow CHG        | `Uptime % for X`, `Incidents for X`, `Mtta/Mttr for X`, CHG       |
| Vulnerabilities   | Qualys VMDR (server-fleet vulns)                         | `Show vulnerability analysis for <severity> on <OS> <hosting>`    |
| SprintData        | Jira sprint data                                         | `Sprint data for X`, `Compare sprint data for X and Y`            |
| Snyk              | Snyk (dependency vulns)                                  | `vulnerability dependencies for X`                                |
| Umbrella          | Cisco Umbrella DNS                                       | `Umbrella dashboard`                                              |
| SentinelOne       | SentinelOne EDR                                          | `SentinelOne dashboard`                                           |
| Silverfort        | Silverfort identity protection                           | `Silverfort dashboard` (RBAC-restricted in many cases)            |

---

## How a Single Query Is Verified — 8-Step Pipeline

Every query — regardless of tool — goes through this exact sequence:

1. **Navigate home** — `page.goto(APP_URL)`, click Home button, wait for chat input.
2. **Submit query** — type into `input[placeholder="Ask me anything about your data..."]`, press Enter.
3. **Poll left-panel for AI Insights completion** — every 3s, looking for *absence* of loading indicators (`Analyzing results…`, `Fetching data…`, `Understanding your question…`, `Processing…`, `Loading…`). Max 2 min wait (3 min for re-runs of stuck queries).
4. **Detect client errors** — scan `document.body.innerText` for `client error`, `http error`, `status: 4/5xx`, `something went wrong`. If found → refresh + retry (max 3 attempts). See [`Global_rules/Client_error/`](Global_rules/Client_error/).
5. **Wait for right-panel visualization** — `wait_for_load_state("networkidle")`, plus 5s cushion (8s for slow buckets — SentinelOne, Umbrella, Snyk, Vulnerabilities, Silverfort).
6. **Extract metric card text** — pull labelled values from the right-side panel (Application Information, Code Quality Metrics, recharts legends, etc.).
7. **Capture full-page screenshots** — initial viewport first, then auto-detect every scrollable panel (left and right independently), scroll each one a viewport at a time, snapping a PNG per scroll step.
8. **Run audit (Chain-of-Thought)** — extract every claim from the AI summary and every value from the metric cards, build a contradiction matrix, classify each query as **Pass / Defect / Warning / Error**.

Outputs land at:
```
smoke_test/evidence/{env}/{DD-MM-YYYY}/{Bucket}/query_{N}_part{M}_{ts}.png
smoke_test/reports/{env}/{DD-MM-YYYY}/Validation_Report.xlsx
smoke_test/reports/{env}/{DD-MM-YYYY}/Smoke_Test_Report.html
```

`consolidate_runs.py` then mirrors all three envs into the global folder:
```
smoke_test/runs/{DD-MM-YYYY}/qa1/
smoke_test/runs/{DD-MM-YYYY}/qa2/
smoke_test/runs/{DD-MM-YYYY}/prod/
smoke_test/runs/{DD-MM-YYYY}/comparison/
```

---

## Verdicts at a Glance

### Per-query verdicts (per environment)

| Verdict   | Trigger                                                                                |
|-----------|----------------------------------------------------------------------------------------|
| **Pass**    | No defects, no warnings — all summary claims align with metric-card evidence.        |
| **Warning** | At least one warning — usually a number cited in the summary that isn't in the cards. |
| **Defect**  | At least one defect — sentiment mismatch, threshold violation, contradiction.         |
| **Error**   | Couldn't capture either panel after retries.                                          |

### Cross-env verdicts (QA2 vs PROD)

| Verdict                  | Meaning                                                                  |
|--------------------------|--------------------------------------------------------------------------|
| **Intent Matches**         | Same status color + same key numbers (within tolerance) + same sentiment. |
| **Intent Differs**         | Status flipped, numbers diverge >10%, or sentiment opposed.              |
| **Both Not Configured**    | Both envs report the app isn't configured for the tool.                  |
| **Env Availability Differs** | One env has it configured, the other doesn't.                          |

### Cross-env verdicts (QA1 vs QA2 vs PROD, 3-way)

| Verdict                  | Meaning                                                                                    |
|--------------------------|--------------------------------------------------------------------------------------------|
| **All Match**              | All three envs aligned on every signal.                                                  |
| **Two Match, One Differs** | Exactly one env stands out — that env is flagged.                                        |
| **All Differ**             | Each env shows materially different data.                                                |
| **Mixed Configuration**    | Some envs have the app configured, others don't.                                         |
| **All Not Configured**     | Same intent on all three (nothing to compare).                                           |

See [`Cross_Environment/intent_comparison_rules.md`](Cross_Environment/intent_comparison_rules.md) for the full decision tree.

---

## Manual Overrides — When the Auto-Detector Is Wrong

Auto-detection **can be wrong**. Specific failure modes:
- A regex pulls the wrong number out of the body text (e.g., the 60-90 day aging count instead of the total).
- The contradiction matrix flips a query to Defect because a 3,000-char summary has more chances to contradict than a 900-char summary.
- The threat-keyword detector trips on words like `block` (which appears in firewall context) without it actually being a security threat.

When a query is flagged as `Intent Differs` but a human reads both summaries and sees the same conclusion, **add it to `MANUAL_OVERRIDES`** in `smoke_test/compare_qa2_prod.py`. The override card still surfaces the auto-detected diffs (dimmed) so reviewers can see why it was flagged originally.

---

## Re-Run Discipline

When a screenshot shows the AI Insights panel is stuck on `Analyzing results…` / `Fetching data…` / `Determining what data to fetch…`:

1. **Don't restart the whole run.** Use `rerun_failed_queries.py <env> <qid1> <qid2> …` — it surgically replaces only those rows in the existing `Validation_Report.xlsx` (with backup), wipes the stale screenshots, and patches the report.
2. **Distinguish real failures from intentional placeholders.** Dashboard queries (`Umbrella dashboard`, `SentinelOne dashboard`, etc.) intentionally return `📊 Your … dashboard visualization is loading on the right panel`. This is **expected**, not a failure — both QA2 and PROD show the same placeholder.
3. **Distinguish real failures from RBAC denials.** Silverfort routinely returns `I'm sorry, but your current role does not have access to Identity Security`. That is the response, not a stuck load.

See [`Global_rules/04_resume_on_failure.md`](Global_rules/04_resume_on_failure.md) and per-tool rules.

---

## File Conventions

- **All scripts use UTF-8 stdout** (`sys.stdout.reconfigure(encoding="utf-8", errors="replace")`) — needed for emoji rendering on Windows consoles.
- **All paths absolute via `pathlib.Path(__file__).resolve().parent`** — never relative `cd`-dependent.
- **Date format is `DD-MM-YYYY`** — matches the user's locale and is consistent across folder names, report filenames, and CLI args.
- **Screenshot naming: `query_{ID}_part{N}_{YYYYMMDD_HHMMSS}.png`** — sortable by query then by part within query.
- **Bucket folders are PascalCase** (`Sonarqube`, `SprintData`, `SentinelOne`) — match the bucket constants in `validator.py`.

---

## What Is *Not* Covered Here (and Where to Look)

- **DB credentials, schema, tables** → see `WORKSPACE_REFERENCE.md` in `Automation_Prototype/`.
- **HTML report theming** → `WORKSPACE_REFERENCE.md` and `smoke_test/generate_html_report.py`.
- **Standalone Sonarqube consistency audit (3 apps × 15 variations)** → `sonarqube/sonarqube_consistency_audit.py`, results under `Sonarqube_runs/`.
- **Standalone Umbrella + SentinelOne combined dashboard audit** → `umbrella_sentinel/umbrella_sentinel_audit.py`.

---

Last revised: **2026-05-06**
