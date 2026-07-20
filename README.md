# Annotet Pulse — Complete Project Guide

> Comprehensive pin-by-pin reference for **everything** you do on the Annotet Pulse QA Automation project.
> Covers product, environments, swaggers, databases, daily/weekly/on-demand workflows, every script, every edge case.
> **If you're new here, start with sections 0 and 0.1 below for the quick-start path. The full guide starts at §1.**

---

## Section 0 — Before You Begin (one-time setup)

Before running any script in this framework, the new owner needs to collect the following from the previous owner (or from the listed source systems) and put them in a `.env` file at the repo root. Use the supplied [`.env.example`](./.env.example) as a template:

```powershell
copy .env.example .env
# then edit .env and fill in the real values
```

### 0.1  Credentials you must obtain

| # | What | Where to get it | Used by | Env var(s) |
|---|---|---|---|---|
| 1 | **Pulse Okta SSO login** (QA1/QA2) | Your own Scholastic Okta account; ensure it has Pulse access in QA envs | smoke_test, regression, kfra audits | `APP_USERNAME`, `APP_PASSWORD` |
| 2 | **Pulse PROD login** | A *separate* account with PROD access — request from Sanjay/Chandramouli. Do **not** reuse your QA account. | prod_regression, prod smoke | `PROD_APP_USERNAME`, `PROD_APP_PASSWORD` |
| 3 | **QA1 Postgres (read-only)** | Sanjay/Chandramouli. Host: `<DB_HOST_dev>` (db `data-ingestion`). ⚠ This is **QA1** despite the misleading "dev" hostname. | daily validation, all SQL audits | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` |
| 4 | **QA2 Postgres (read-only)** | Sanjay/Chandramouli (pending as of 11-Jun-2026) | daily validation on QA2 (when avail.) | `QA2_DB_HOST`, `QA2_DB_USER`, `QA2_DB_PASSWORD` |
| 5 | **PROD Postgres** | *Not available* — direct prod DB access is intentionally not granted. Skip this; PROD validation is API-only. | — | — |
| 6 | **OpsGenie API key (GenieKey)** | OpsGenie console → Settings → API integrations → existing key from previous owner, or create new "read-only" key | daily validation (`opsgenie_metrics` check) | `OPSGENIE_API_KEY` |
| 7 | **StatusPage OAuth token** | StatusPage admin → API Keys (page `ylsc03tlm5dq`) | daily validation (`statuspage_metrics` check) | `STATUSPAGE_API_KEY` |
| 8 | **Site24x7 OAuth credentials** | Zoho/Site24x7 admin console → Developer console → existing app credentials. Three pieces: client_id, client_secret, refresh_token | daily validation (`site24x7_metrics` check) | `SITE24X7_CLIENT_ID`, `SITE24X7_CLIENT_SECRET`, `SITE24X7_REFRESH_TOKEN` |
| 9 | **Pulse mcp-client base URLs** | Already documented in `.env.example`. Override only if endpoints move. | intent / kfra / cache audits | `MCP_QA1_BASE`, `MCP_QA2_BASE` |
| 10 | **Pulse UI base URLs** | Already documented in `.env.example`. Override only if URLs move. | smoke / regression | `PULSE_QA1_URL`, `PULSE_QA2_URL`, `PULSE_PROD_URL` |

> 🔒 **The `.env` file is gitignored.** Never commit it. Never share it via Slack/email — share creds via 1Password or whatever the team's standard secret-vault is.

### 0.2  Source-system access you must request

Beyond API keys, the new owner also needs **read access in the source consoles** to manually export the CSVs that drive Section 1 of the daily validation:

| Console | Why you need it | Exports needed |
|---|---|---|
| **ServiceNow CMDB** | Workstations / Servers / Applications source-of-truth count | `cmdb_ci_computer.csv`, `cmdb_ci_server.csv`, `cmdb_ci_appl.csv` (filter: `Install Status = Installed`) |
| **Cisco Umbrella console** | Endpoint coverage CSV | Deployments → Roaming Computers → Export CSV |
| **SentinelOne console** | Endpoint Full Report | Sentinels → Export Full Report |
| **OpsGenie** | Alert tags + per-day counts (optional — API covers this) | UI access for spot-checks |
| **StatusPage admin** | Component list + incident history | UI access for spot-checks |
| **Site24x7** | Monitor inventory | UI access for spot-checks |
| **Pulse UI (QA1/QA2/PROD)** | Smoke + regression target | Okta SSO login |

Request these from your manager + Sanjay/Chandramouli on day 1.

### 0.3  Local tooling you must install

| Tool | Version | Why | Install |
|---|---|---|---|
| Python | 3.10+ | All audit scripts | `winget install Python.Python.3.12` |
| Node.js | 18+ | Playwright runtime | `winget install OpenJS.NodeJS.LTS` |
| Playwright browsers | latest | smoke/regression | `python -m playwright install chromium` |
| `gh` CLI | latest | optional, to push to GitHub | `winget install GitHub.cli` |
| Python deps | (see below) | psycopg2, pandas, openpyxl, requests, playwright, python-dotenv, tabulate | `pip install -r requirements.txt` (or one-shot the imports) |

```powershell
# One-time install
pip install psycopg2-binary pandas openpyxl requests playwright python-dotenv tabulate
python -m playwright install chromium
```

### 0.4  First-run sanity check

After setting up `.env` and installing deps, verify everything is wired:

```powershell
# 1. DB connection works
python -c "import os; from dotenv import load_dotenv; load_dotenv(); import psycopg2; c=psycopg2.connect(host=os.getenv('DB_HOST'), port=5432, dbname=os.getenv('DB_NAME'), user=os.getenv('DB_USER'), password=os.getenv('DB_PASSWORD'), sslmode='require'); print('DB OK')"

# 2. OpsGenie key works
python -c "import os, requests; from dotenv import load_dotenv; load_dotenv(); r=requests.get('https://api.opsgenie.com/v2/alerts/count', headers={'Authorization': f'GenieKey {os.getenv(\"OPSGENIE_API_KEY\")}'}); print('OpsGenie:', r.status_code)"

# 3. Pulse Okta login works (will open a browser; complete MFA once)
cd Automation_Prototype\smoke_test
python validator_env.py qa1   # Ctrl-C after first query lands successfully
```

If all 3 pass → you are operational. Proceed to §0.5 Quick Start below.

---

## Section 0.5 — Quick Start (30 min to operational)

### Step 1 — Read the basics
1. This document (~600 lines) — the master reference
2. `CLAUDE.md` — bootstraps Claude with project conventions (auto-read by Claude on session start)
3. `Automation_Prototype/tools/DAILY_VALIDATION_RUNBOOK.md` — daily DB validation SQL

### Step 2 — Look around

```
Automation/
├── README.md                          ← you are here (THE master doc)
├── CLAUDE.md                          ← Claude's auto-loaded instructions
├── Automation_Prototype/              ← Playwright audit code + runbook
│   ├── smoke_test/                    daily 40-query smoke test
│   ├── qa1/qa2/prod_regression/       regression suites per env
│   ├── tools/                         daily DB validation + DAILY_VALIDATION_RUNBOOK.md
│   ├── rule_book/                     per-tool global rules
│   └── _regression_lib.py             shared regression library
├── source_csvs/YYYY-MM-DD/            daily source-data exports
├── scripts/                           top-level audit scripts (organized by purpose)
│   ├── intent_audits/
│   ├── kfra_audits/
│   └── complex_query_audit/
├── reports/                           audit outputs (sub-grouped)
├── docs/                              extra markdown references
├── reference/                         canonical SQL files
└── archive/                           old files (kept for reference)
```

### Step 3 — Run your first daily DB validation

```powershell
# 1. Save today's source CSVs to source_csvs/YYYY-MM-DD/
#    (S1 Full Report, Umbrella export, SN CMDB workstations/servers/applications)

# 2. Run the validation one-pager
cd Automation_Prototype\tools
python daily_validation_onepager.py
```

Output → `Automation_Prototype/tools/reports/daily_onepager_<DD-MM-YYYY>.html`. Then publish the daily message (template in §6.5).

### Step 4 — Run a smoke test on one env

```powershell
cd Automation_Prototype\smoke_test
python validator_env.py qa1   # or qa2, prod
```

### Step 5 — Open Claude Code in this workspace

Claude auto-reads `CLAUDE.md`. Try casual phrases — Claude knows what they mean:
- *"do the daily job validation"*
- *"run smoke on qa1 qa2 prod"*
- *"give me the full daily message"*
- *"check db for opsgenie"*

Full shortcut catalog in `CLAUDE.md` §13.

---

## Section 0.6 — First-Day Checklist

- [ ] **Complete §0 setup (credentials, source access, local tooling, sanity check)** ← do this FIRST
- [ ] Read §1–§5 of this guide (overview, role, envs, swaggers, DB)
- [ ] Read `CLAUDE.md` fully (conventions + shortcuts)
- [ ] Read `Automation_Prototype/tools/DAILY_VALIDATION_RUNBOOK.md`
- [ ] Open Pulse UI on QA1, log in via Okta, browse the chat panel
- [ ] Run `python Automation_Prototype/tools/daily_validation_onepager.py` — see it work
- [ ] Look at yesterday's daily message format (most recent `daily_onepager_*.html`)
- [ ] Run a smoke test on QA1 only: `python validator_env.py qa1`
- [ ] Browse a recent smoke screenshots viewer (e.g. `smoke_test/reports/qa1/.../Screenshots_Viewer.html`)
- [ ] Open Claude Code in this workspace, type *"give me the project layout"* — verify Claude loaded CLAUDE.md

---

## Section 0.2 — "Where to find things when something goes wrong"

| Symptom / question | Look at |
|---|---|
| "What does this user shortcut phrase mean?" | `CLAUDE.md` §13 |
| "How do I run Y?" | Section 0 quick-start above, or `CLAUDE.md` §8 |
| "Why does table Z show stale data?" | This guide §12 (known quirks) |
| "What's the SQL filter for table W?" | This guide §5 (database) |
| "What does the daily message look like?" | This guide §6.5 (also in `CLAUDE.md` §5.5) |
| "Smoke test broke. How do I resume?" | This guide §7.6 |
| "I see something weird in the data" | This guide §15 (troubleshooting) |
| "Help me onboard another person later" | This guide — entire section 0 |
| "Where's the canonical Umbrella/S1 SQL?" | `reference/umbrella_sql_queries.txt`, `reference/sentinelone_sql_queries.txt` |

---

## Table of Contents (full guide)

0. [Before You Begin (one-time setup)](#section-0--before-you-begin-one-time-setup)
1. [What is Annotet Pulse](#1-what-is-annotet-pulse)
2. [Your Role](#2-your-role)
3. [Environments](#3-environments)
4. [Swagger / API Endpoints](#4-swagger--api-endpoints)
5. [Database](#5-database)
6. [Daily Job Validation Workflow](#6-daily-job-validation-workflow)
7. [Smoke Test Workflow](#7-smoke-test-workflow)
8. [Regression Workflow](#8-regression-workflow)
9. [Intent API Audit Workflow](#9-intent-api-audit-workflow)
10. [KFRA vs AI Insights Audit](#10-kfra-vs-ai-insights-audit)
11. [Cache Operations](#11-cache-operations)
12. [Known Quirks & Edge Cases](#12-known-quirks--edge-cases)
13. [Credentials Reference](#13-credentials-reference)
14. [Scripts Inventory](#14-scripts-inventory)
15. [Troubleshooting](#15-troubleshooting)
16. [Glossary](#16-glossary)

---

## 1. What is Annotet Pulse

**Annotet Pulse** is Scholastic's internal AI-powered observability/quality dashboard. It aggregates data from multiple monitoring + dev tools and presents:

- **Cards / Dashboards** — for each of 36 tracked applications, a snapshot of code quality, defects, vulnerabilities, performance, uptime, security coverage, etc.
- **KFRA** (Key Findings & Recommended Actions) — auto-generated narrative findings for each app.
- **AI Insights** — Top 3 LLM-generated insights with recommendations + business-impact projections.
- **Chat assistant** — natural-language Q&A over all this data via `/v2/chat/stream`.

### How data flows

```
External tools          Daily ingest jobs           Postgres DB
(consoles / APIs)   ──►  (run ~13:45–14:45)   ──►  (data-ingestion)
                                                        │
                                                        ▼
                                              mcp-client backend
                                                        │
                                                        ▼
                                              Pulse UI dashboard
                                                + AI chat panel
```

### Tools feeding Pulse

| Tool | Domain | What it provides |
|---|---|---|
| ServiceNow CMDB | Asset inventory | workstations, servers, applications |
| Cisco Umbrella | DNS security | endpoint protection status |
| SentinelOne | EDR | agent coverage, version, compliance |
| Qualys VMDR | Vuln scanner | OS-level vulnerabilities |
| Qualys WAS | Web app scanner | web-app vulnerabilities |
| Wiz | Cloud security | cloud workload vulnerabilities |
| Snyk | SCA | dependency vulnerabilities |
| SonarQube | Code quality | quality + coverage + maintainability |
| Datadog | APM | latency, page load, performance |
| OpsGenie | Alerting | alerts, MTTA, MTTR |
| StatusPage | Public status | incidents, downtime, uptime |
| Site24x7 | Synthetic monitoring | URL uptime, RBM browser monitors |
| Silverfort | Identity security | account / SA inventory |
| ServiceNow CHG | Change mgmt | emergency change requests |
| Jira | Issue tracking | defects, sprint stories |
| Proofpoint DLP | Endpoint DLP | endpoint compliance |

---

## 2. Your Role

You are the **QA Automation** owner. Day-to-day, you:

1. **Validate the DB daily** against the source consoles (CEO directive: "validate the DB and source data daily after the jobs run and publish the results").
2. **Run smoke tests daily** on QA1 + QA2 + PROD — 40 NL queries × 3 envs.
3. **Run regressions** periodically — 9-tool × 36-app screenshot suites for cross-env diffs.
4. **Audit the AI** — KFRA vs AI Insights coverage, intent-API consistency.
5. **Publish reports** — daily message in standard format, HTML side-by-side reports.

---

## 3. Environments

The Annotet Pulse stack has 3 independent environments — separate UIs, separate DBs, separate ingest jobs.

| | QA1 | QA2 | PROD |
|---|---|---|---|
| **UI URL** | `https://pulse.example.internal` | `https://pulse.example.internal` | `https://pulse.example.internal` |
| **mcp-client API** | `https://mcp-client-qa1.example.internal` | `https://mcp-client-qa2.example.internal` | (not exposed externally for tests) |
| **Swagger UI** | `/docs` | `/docs` | n/a |
| **Postgres DB** | `<DB_HOST_dev>` (despite name — this IS QA1) | (separate host, credentials pending) | (separate host, not available) |
| **Auth** | Okta SSO via `pulse.example.internal` | Same | Same |
| **Session dir** | `Automation_Prototype/session_data/` | `session_data_qa2/` | `session_data_prod/` |

### ⚠ Environment gotchas

- **`annotet-dev` is QA1**, not QA2. The hostname is misleading. Always confirm DB host matches the env before claiming counts.
- **QA2 DB credentials are pending** (chasing Sanjay/Chandramouli).
- **PROD DB credentials are not available** ("prod credentials i wont get" — explicit user statement).
- **Standard credentials** for the Pulse UI:
  - `APP_USERNAME=<REDACTED:APP_USERNAME>`
  - `APP_PASSWORD=<REDACTED:APP_PASSWORD>`

### Smoke-test env config

In `validator_env.py`:
- `qa1` — uses `.env` `APP_USERNAME`/`APP_PASSWORD`, session in `session_data/`
- `qa2` — uses `.env`, session in `session_data_qa2/`
- `prod` — hardcoded `<REDACTED:APP_USERNAME>` / `<REDACTED:APP_PASSWORD>`, session in `session_data_prod/`

---

## 4. Swagger / API Endpoints

### 4.1 Where to find the swagger

- QA1: <https://mcp-client-qa1.example.internal/docs>
- QA2: <https://mcp-client-qa2.example.internal/docs>
- OpenAPI spec JSON: `/openapi` (e.g. `https://mcp-client-qa1.example.internal/openapi`)

### 4.2 Endpoint catalog (QA1 has 72 endpoints, QA2 has 67)

#### Chat / AI

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/chat` | Chat (non-streaming) |
| POST | `/v2/chat/stream` | Chat (Server-Sent Events stream) — **the production chat endpoint** |

#### Intent classifier

| Method | Path | Purpose |
|---|---|---|
| POST | `/v2/intent` | **Production canonical intent extractor** — returns `canonical` + `chat` + `cards` + `meta` blocks |
| POST | `/intent/test` | Raw LLM extractor (debug) — returns `rawExtraction` + `fuzzyMatchedProjects` |
| POST | `/intent/chat-test` | Chat-side step-1 classifier (debug) — returns `chatClassifierOutput` |
| POST | `/v2/intent/batch` | Batch intent extraction |
| GET | `/v2/intent/stats` | Cache + in-flight diagnostics |
| GET | `/v2/intent/version` | Build version |

#### Cards / Dashboards

| Method | Path | Purpose |
|---|---|---|
| POST | `/cards/get_all_metrics` | Unified metrics for all cards on the dashboard |
| POST | `/cards/v1/insights` | **Top 3 AI Insights for a specific card type** — separate from card data for faster loading |
| POST | `/cards/cache/invalidate` | Invalidate cache entries |
| GET | `/cards/cache/status` | Cache statistics |
| POST | `/cards/vulnerability/export` | Export vulnerability findings CSV |

#### Reports / Scheduler / Admin

| Method | Path | Purpose |
|---|---|---|
| POST | `/reports/generate_qa_lead_report` | QA Lead Area Report |
| GET | `/v1/scheduler/configs` | All ingest job configs |
| GET | `/v1/scheduler/runs` | Run history |
| POST | `/v1/scheduler/configs/{toolKey}/run` | Trigger manual ingest run |
| GET | `/v1/scheduler/alerts/configs/{metricKey}` | Get alert config |

#### Sprint / Quality / Security home

| Method | Path | Purpose |
|---|---|---|
| GET | `/v1/sprint/home` | Sprint throughput dashboard |
| GET | `/v1/quality/home` | Quality home dashboard |
| GET | `/v1/security/home` | Security home dashboard |

### 4.3 cardType enum (used by `/cards/v1/insights`)

```
functional, quality, operational, performance, sprintdata,
vulnerability, umbrella, sentinelone, proofpoint, supportability
```

**Mapping from query tool to cardType:**

| Tool category in queries | cardType |
|---|---|
| Snyk (vulnerabilities-as-code-quality) | `quality` |
| SonarQube | `quality` |
| Datadog | `performance` |
| Jira (defects) | `functional` |
| Sprint metrics | `sprintdata` |
| Vulnerability (broad) | `vulnerability` *or* `quality` (per case) |
| Umbrella | `umbrella` |
| SentinelOne | `sentinelone` |
| Proofpoint | `proofpoint` |

### 4.4 selectedModel options

```
gpt-4.1 · gpt-4.1-mini · gemini-2.5-pro · gemini-2.5-flash (default) · claude-sonnet-4
```

### 4.5 Sample `/v2/intent` response structure

```json
{
  "query": "performance of CMDM",
  "canonical": {
    "classification": "tools" | "direct" | "out_of_scope",
    "outOfScopeReason": null,
    "projects": ["schl cmdm"],
    "isMultiProject": false,
    "questionType": "detailed" | "comparison" | ...,
    "metricCategory": "performance" | "quality" | ...,
    "intents": "performance",
    "dashboardType": null,
    "timePeriodDays": "NA",
    "bypass": {
      "canBypass": true,
      "reason": "pattern_matched" | "regex_org_wide" | ...,
      "tools": ["scholastic_datadog_query_datadog_natural_language"],
      "domain": "datadog_perf",
      "toolParams": {...}
    },
    "source": "lru_cache_hit" | "regex_bypassable" | "unified_llm"
  },
  "chat": { ... },     // mirrors canonical but in chat-stream format
  "cards": { ... },    // feeds /cards/get_all_metrics
  "meta": { "source": ..., "totalTimeMs": ..., "version": "2.0.0-alpha.6" }
}
```

### 4.6 `/v2/chat/stream` response (SSE format)

Stream of `event: progress` / `event: message` / `event: end` named events. Important message types:

- `type: answer` — natural-language answer text (chunked)
- `type: structured_answer` — sections: `executive-summary`, `vulnerability-breakdown`, `key-findings`
- `type: table` — structured tabular data
- `type: chart` — visualization config + data

The `executive-summary` section = the **"Response"** the UI shows below KFRA. The `key-findings` section = **KFRA**.

### 4.7 Postman collection

Pre-built at `Automation_Prototype/tools/daily_validation_postman_collection.json` — import once, then click to validate Site24x7 / OpsGenie / StatusPage APIs from the GUI.

---

## 5. Database

### 5.1 Connection (QA1)

```python
host="<DB_HOST_dev>"
port=5432
dbname="data-ingestion"
user="<REDACTED:DB_USER>"
password="<REDACTED:DB_PASSWORD>"
sslmode="require"
```

> **READ-ONLY mode preferred:** `conn.set_session(readonly=True, autocommit=True)` to prevent accidental writes.

### 5.2 Schema map

#### Asset inventory (ServiceNow CMDB → DB)

| DB Table | Source | Canonical filter | Purpose |
|---|---|---|---|
| `cmdb_workstations_new` | `cmdb_ci_computer` | `deleted_at IS NULL AND install_status='Installed'` | All workstations / laptops (~5,200) |
| `cmdb_servers` | `cmdb_ci_server` | `deleted_at IS NULL AND install_status='Installed'` | All servers (~1,600) |
| `cmdb_applications` | `cmdb_ci_appl` | `deleted_at IS NULL` | Applications catalog (~1,924) |
| `cmdb_networking_devices` | `cmdb_ci_*` networking | `deleted_at IS NULL` | Networking CIs |
| `cmdb_summary` | (computed) | n/a | Daily summary snapshot |

> ⚠ **`cmdb_workstations_new` is the canonical workstation table** — not the legacy `cmdb_workstations` (which has ~21K bloated rows and no `deleted_at` column). User directive: always use `_new`.

#### Security tools

| DB Table | Tool | Filter | Notes |
|---|---|---|---|
| `umbrella_coverage_snapshot` | Cisco Umbrella | `deleted_at IS NULL` | ~5,000 endpoints |
| `s1_coverage_snapshot` | SentinelOne | `deleted_at IS NULL AND machine_type IN ('desktop','laptop','server')` | k8s nodes excluded from CSV comparison |
| `vulnerability_findings` | Wiz + Qualys VMDR + Qualys WAS | `source IN ('WIZ','QUALYS_VMDR','QUALYS_WAS')` | Combined vuln table |
| `qualys_detections` | Qualys (legacy/snapshot) | — | **Don't trust updated_at** — see §12 |
| `qualys_kb` | Qualys KB | — | Knowledge base, rarely changes |
| `silverfort_sa_snapshot` | Silverfort | — | Service-account snapshot |
| `proofpoint_dlp_endpoints` | Proofpoint | `last_seen` | Endpoint DLP |

#### Application metrics (daily aggregates)

| DB Table | Tool | Filter | Notes |
|---|---|---|---|
| `code_quality_metrics` | SonarQube | `recorded_at` | Per-day per-app SonarQube metrics |
| `functional_quality_metrics` | SonarQube quality gates | `recorded_at` | |
| `application_performance_metrics` | Datadog | `recorded_at` | The real Datadog live data |
| `sam_datadog_metrics` | Datadog (legacy) | — | **Stale — don't trust as source-of-truth** |
| `sprint_snyk_metrics` | Snyk per-sprint | — | Sprint-keyed |
| `sprint_stories` | Jira | — | Stories per sprint |
| `sprint_jira_defects` | Jira | — | Defects per sprint |
| `sprint_sonarqube_metrics` | SonarQube per-sprint | — | |

#### Operational metrics

| DB Table | Tool | Schema notes |
|---|---|---|
| `opsgenie_metrics` | OpsGenie | per-app-per-day: `total_alerts`, `avg_chm_mtta_min`, `avg_ch_mttr_min`, `alert_fatigue_percent`. **Only 4 apps tracked**: ASO, AEM, RCO_US, crm. |
| `statuspage_metrics` | StatusPage | per-app-per-day: `p1_critical`, `p2_major`, …, `total_incidents`, `downtime_hours`, `uptime_percent`. **Only 15 apps tracked**. |
| `site24x7_metrics` | Site24x7 | per-monitor-per-day: `availability_percentage`, `downtime_duration`, `mtbf`, `mttr`, `status`. **205 distinct monitors** (4 ingested types: RESTAPI / REALBROWSER / URL / HOMEPAGE). |

#### Reference tables

| DB Table | Purpose |
|---|---|
| `actual_applications` | **The canonical 36 applications** (application_id, application_name, jira_team_name, team_description) |
| `apps.txt` (file, not DB) | App list used by smoke/regression queries |
| `import_tools` | Tool catalog metadata |
| `import_job_runs` | **Every ingest job invocation** (started_at, status, records_imported, records_updated, error_message) — **use this for freshness verification** |

### 5.3 The 36 applications (from `actual_applications`)

```
aem corp, aem enterprise, amazon mq, amazon sftp, aso_tcb,
bookfairs ca, bookfairs us, classroom magazine, cmdm, core services,
data engineering, data lake engineering, ecms, erp services, fatpipe pos,
fusion, iam services, is common services, kafka, kong,
message bridge, mqseries/messagebroker/ics, myscholastic, nwri, otc ebs services,
otm services, payment portal, pmdm, reading clubs online ca, reading clubs online us,
royalties, sfdc, stateprogram, stored value, teachables, wmi
```

> ⚠ Alias normalization: `cmdm` → `schl cmdm` (canonical name used by `/v2/intent`). `aem-corp` is the canonical form; `aem corp` (with space) is the user-typed alias.

### 5.4 Reading freshness correctly

**Trust `import_job_runs` over `updated_at`:**

```sql
-- Did each ingest job run today?
SELECT tool_key, MAX(started_at), MAX(status),
       SUM(records_imported), SUM(records_updated)
FROM public.import_job_runs
WHERE started_at >= CURRENT_DATE
GROUP BY tool_key ORDER BY tool_key;
```

Some tables (`qualys_detections`, `qualys_kb`, `sam_datadog_metrics`) have a static `updated_at` that doesn't reflect new writes. See §12.

### 5.5 Canonical SQL queries (the source of truth)

| File | Purpose |
|---|---|
| `c:\Users\RLE2016\Desktop\Automation\umbrella_sql_queries.txt` | 8 canonical Umbrella dashboard SQL queries |
| `c:\Users\RLE2016\Desktop\Automation\sentinelone_sql_queries.txt` | 10 canonical S1 SQL queries (includes FINAL REPRODUCER section with hardcoded GA versions) |

---

## 6. Daily Job Validation Workflow

> Runbook: `Automation_Prototype/tools/DAILY_VALIDATION_RUNBOOK.md`
> Driver script: `Automation_Prototype/tools/daily_validation_onepager.py`

### 6.1 What it covers

8 source-data buckets + 12 presence-check tools = **20 data flows validated per day**.

### 6.2 Tier 1 — Source-data reconciliation (8 buckets)

For each bucket: pull a count from the source (CSV or API), pull a count from the DB, compute delta.

| Bucket | Source | DB Filter |
|---|---|---|
| Workstations | ServiceNow CSV (`cmdb_ci_computer.csv`) | `cmdb_workstations_new WHERE deleted_at IS NULL AND install_status='Installed'` |
| Servers | ServiceNow CSV (`cmdb_ci_server.csv`) | `cmdb_servers WHERE deleted_at IS NULL AND install_status='Installed'` |
| Applications | ServiceNow CSV (`cmdb_ci_appl.csv`) | `cmdb_applications WHERE deleted_at IS NULL` |
| Umbrella endpoints | Umbrella console CSV | `umbrella_coverage_snapshot WHERE deleted_at IS NULL` |
| SentinelOne endpoints | S1 console "Full Report" CSV | `s1_coverage_snapshot WHERE deleted_at IS NULL AND machine_type IN ('desktop','laptop','server')` *(k8s excluded to match CSV)* |
| OpsGenie alerts | OpsGenie REST API (per tag, per day) | `opsgenie_metrics.total_alerts` summed for 4 tracked tags |
| StatusPage incidents | StatusPage REST API | `statuspage_metrics.total_incidents` summed for latest date |
| Site24x7 monitors | Site24x7 OAuth API | `site24x7_metrics` distinct `monitor_id` for latest date |

### 6.3 Tier 2 — UI ↔ DB presence check (12 tools)

| Tool | Table |
|---|---|
| Qualys | `qualys_detections` (134K rows — note: stale per §12, real Qualys data lands in `vulnerability_findings`) |
| Qualys KB | `qualys_kb` |
| Qualys WAS | `vulnerability_findings WHERE source='QUALYS_WAS'` |
| Proofpoint DLP | `proofpoint_dlp_endpoints` |
| Wiz | `vulnerability_findings` |
| Silverfort | `silverfort_sa_snapshot` |
| SN Networking | `cmdb_networking_devices` |
| Assets Sync | `assets` |
| SonarQube | `code_quality_metrics` |
| SonarQube QM | `functional_quality_metrics` |
| Datadog | `sam_datadog_metrics` (legacy — live lands in `application_performance_metrics`) |
| Snyk | `sprint_snyk_metrics` |
| Jira | `sprint_stories` |

### 6.4 Daily file layout

Each day's source CSVs go into a date-named folder under `c:\Users\RLE2016\Desktop\Automation\`:

```
21-may/
22-may_docs/
25-may/
01-june/
June-2/
june 3/
June 4/
June 5/
June-11/
```

Inside each: `<DD>June_Sentinels_Full_Report_*.csv`, `<DD>June_Umbrella.csv`, `cmdb_ci_appl*.csv`, `cmdb_ci_computer*.csv`, `cmdb_ci_server*.csv`.

### 6.5 Daily message format (the standard published format)

```
Daily jobs Validation — <DD Month YYYY>

Completed today's daily validation after the jobs ran:

1. Validated against source data (8 buckets):
[Table: Bucket | Source | Source count | DB count | Delta]

2. UI ↔ DB check for remaining tools:
[Table: Tool | Table | Rows]

All N tools have data in their respective tables. Jobs ran successfully today.
```

**Required:**
- Section 1 always has 8 buckets in this order
- Section 2 has 12 tools (with Qualys WAS as a separate row recently added)
- Latest dates in OpsGenie/StatusPage/Site24x7 should typically be **today − 1 day** (ingest captures yesterday's full day)
- **NEVER include Site24x7 row in Section 2** (user removed it — it belongs in Section 1)
- **NEVER include ServiceNow CMDB `cmdb_summary` row in Section 2** (user removed it)

### 6.6 OpsGenie tag → app mapping (only 4 tracked)

| DB `tag` | DB `app_name` | Real-world app |
|---|---|---|
| ASO | aso_tcb | Scholastic Store Online / Teacher Store Online |
| AEM | aem-corp | Corporate AEM |
| RCO_US | reading clubs online us | Reading Clubs Online US |
| crm | sfdc | Salesforce CRM |

### 6.7 Step-by-step daily procedure

1. **Save today's CSVs** to a date-named folder (e.g. `c:\...\Automation\June-11\`):
   - SentinelOne Full Report export
   - Umbrella console export
   - SN CMDB exports (workstations, servers, applications)
2. **Run validation**:
   - Either: `python Automation_Prototype/tools/daily_validation_onepager.py` (generates HTML)
   - Or: ad-hoc script that reads the CSVs + queries DB + prints the table
3. **Verify API tools** by calling the 3 API endpoints (or use the Postman collection)
4. **Compose daily message** in the standard format
5. **Flag anomalies** — failed ingest jobs, stale data, source-DB mismatches > expected drift

---

## 7. Smoke Test Workflow

### 7.1 What it does

`validator_env.py` opens the Pulse UI (Playwright + Okta SSO), runs 40 NL queries from `smoke_test/queries.txt` against the chat panel, captures the AI summary + metric panel screenshots, audits for content alignment, and produces an Excel + HTML report.

### 7.2 Run on a single env

```bash
cd Automation_Prototype/smoke_test
python validator_env.py qa1   # or qa2, prod
```

### 7.3 Run on all 3 envs in parallel

Launch each in background:
```bash
python validator_env.py qa1 > run_qa1_<YYYYMMDD>_smoke.log 2>&1 &
python validator_env.py qa2 > run_qa2_<YYYYMMDD>_smoke.log 2>&1 &
python validator_env.py prod > run_prod_<YYYYMMDD>_smoke.log 2>&1 &
```

### 7.4 Output layout

```
smoke_test/
  reports/qa1/DD-MM-YYYY/
    Validation_Report.xlsx       # 40-row audit data
    Smoke_Test_Report.html       # HTML dashboard
    _progress.xlsx               # checkpoint file
  evidence/qa1/DD-MM-YYYY/{Bucket}/
    query_1_part1_*.png
    query_1_part2_*.png
    ...
```

### 7.5 Per-query verdict logic

- **Pass** — AI summary text aligns with the metric panel (no defects, no warnings)
- **Defect** — material disagreement (e.g., AI says "100% coverage" but panel shows 75%)
- **Warning** — soft mismatch (e.g., prose vs numbers)
- **Error** — failed to load (browser crash, timeout)

### 7.6 Resume on failure

`_progress.xlsx` is treated as the source of truth — relaunch the script and OK rows are skipped, only NOT-OK rows are retried. **Never delete the runs/ folder or screenshots on failure.**

### 7.7 3-env comparison report

After all 3 envs run, generate `3env_comparison_DD-MM-YYYY.html`:
```bash
python Automation_Prototype/smoke_test/build_3env_smoke_report.py
```

Shows all 40 queries × QA1/QA2/PROD side-by-side with color-coded statuses and a ✓/✗ match column.

---

## 8. Regression Workflow

### 8.1 Scope

Each regression run: **N query templates × 36 apps = N × 36 queries per env**. Captures Left-then-Right panel screenshots. Used for cross-env diff analysis.

### 8.2 Driver scripts

| Script | Env |
|---|---|
| `qa1_regression/run_qa1_regression.py` | QA1 |
| `qa2_regression/run_qa2_regression.py` | QA2 |
| `prod_regression/run_prod_regression.py` | PROD |

All 3 use `_regression_lib.py` and `apps.txt`. The queries file can be overridden:
```bash
QUERIES_FILE_OVERRIDE="path/to/custom_queries.txt" python run_qa1_regression.py
```

### 8.3 Query files

| File | Purpose |
|---|---|
| `smoke_test/queries_9tools.txt` | Standard 9-tool suite (Sonarqube, Snyk, Datadog, Jira, Sprint, Vulnerability, Statuspage, Opsgenie, Site24x7) |
| `smoke_test/queries_ops3tools.txt` | StatusPage + OpsGenie + Site24x7 only |
| `smoke_test/queries_statuspage_opsgenie.txt` | StatusPage + OpsGenie only |

### 8.4 Resume behavior

`_progress.xlsx` is again the resume source. Any row with `Screenshots > 0` is treated as "done" and skipped on relaunch. Only the truly empty rows (SKIPPED_CLIENT_ERROR with 0 shots) get retried.

> **Key insight from memory:** *"Screenshots are the source of truth not some random ids."* A TIMEOUT-labeled row with 3 captured shots is real data — don't re-run it.

### 8.5 Output layout

```
qa1_regression/
  runs/DD-MM-YYYY/
    _progress.xlsx
    {app}/{Tool}/qNNNN_template_partN_*.png
```

---

## 9. Intent API Audit Workflow

### 9.1 The 3 intent endpoints

| Endpoint | Layer it exposes |
|---|---|
| `POST /v2/intent` | Full production pipeline (LLM extract → fuzzy match → canonicalize → bypass logic) |
| `POST /intent/test` | Raw LLM extractor + fuzzy match (debug — exposes pre-canonicalization output) |
| `POST /intent/chat-test` | Chat-side step-1 classifier only |

### 9.2 Comparison scripts

| Script | What it does |
|---|---|
| `compare_intent_endpoints.py` | 50 mixed queries v2/intent vs chat-test |
| `compare_intent_endpoints_v2.py` | Round 2: 50 out-of-vocab queries |
| `compare_intent_endpoints_v3.py` | Round 3: 50 canonical-pattern queries |
| `compare_intent_endpoints_v4.py` | Round 4: 50 more canonical queries |
| `intent_36_apps_simple.py` | 36 apps × 1 query each, simple structure |
| `intent_36_apps_full.py` | 36 apps × 6 metrics = 216 calls |
| `run_complex_queries_v2intent.py` | 100 complex queries against v2/intent only |
| `build_insights_report.py` / `_2way.py` / `_3way.py` / `build_normalization_report.py` | Insights HTML reports comparing 2-3 endpoints |

### 9.3 Standard fields to extract per response

From `/v2/intent`:
- `canonical.classification` (tools / direct / out_of_scope)
- `canonical.projects` (canonical app names)
- `canonical.isMultiProject`
- `canonical.questionType` (detailed / comparison / …)
- `canonical.metricCategory`
- `canonical.intents`
- `canonical.bypass.canBypass`, `.tools`, `.domain`
- `canonical.source` (lru_cache_hit / regex_bypassable / unified_llm)
- `meta.totalTimeMs`

### 9.4 Categorization of cross-endpoint diffs

| Category | What it means |
|---|---|
| **MATCH** | All compared fields identical |
| **BYPASS-PATH ONLY** | Same final classification, just different bypass route — semantically equivalent |
| **APPS DIFFER** | One endpoint resolved apps to canonical names, the other kept literal user text (e.g., `cmdm` vs `schl cmdm`) |
| **INTENT DIFFERS** | Different intent string (e.g., one adds enrichment tags) |
| **CLASSIFICATION DIFFERS** | One returns `tools`, the other returns `direct` — real bug |

### 9.5 Documented findings

- **For canonical regression/smoke vocabulary**: ~96% semantic agreement across endpoints (rounds 3 + 4 = 100 queries → 96 semantic match).
- **For out-of-vocab phrasing** ("CVE", "SLA", "velocity", "alert fatigue"): ~38% match — exposes classifier gaps.
- **Slash app names** (`mqseries/messagebroker/ics`): chat-test splits on `/`, v2/intent keeps whole. Real bug in chat-test post-processing.
- **`cmdm → schl cmdm` normalization**: only v2/intent applies fuzzy-match canonicalization.

---

## 10. KFRA vs AI Insights Audit

### 10.1 What it audits

For a given query, are the **KFRA** (Key Findings & Recommended Actions from `/v2/chat/stream`) and the **AI Insights** (Top 3 insights from `/cards/v1/insights`) saying the same thing?

### 10.2 Output

`c:\Users\RLE2016\Desktop\Automation\kfra_vs_ai_insights_audit.xlsx` — 154 rows currently, 5 columns:

| # | Tool | Query | AI Insights Response | KFRA Response |
|---|---|---|---|---|

### 10.3 Scripts

| Script | Purpose |
|---|---|
| `fill_kfra_audit.py` | Original 12 queries |
| `fill_kfra_audit_more.py` | Append more |
| `fill_kfra_audit_clean.py` | Re-fill with unique session IDs (fix cross-query bleed) |
| `fill_kfra_audit_50more.py` | +50 |
| `fill_kfra_audit_80more.py` | +80 (checkpoints every 10 rows) |

### 10.4 Important: unique session_id per query

The `/v2/chat/stream` endpoint uses `session_id` to fetch "last 3-4 messages for context". If you use the same session_id across queries, **prior queries leak into later responses**. Always use a fresh UUID per query.

### 10.5 Important: cardType for AI Insights

| Query tool | cardType to pass to `/cards/v1/insights` |
|---|---|
| Snyk | `quality` |
| SonarQube | `quality` |
| Datadog | `performance` |
| Jira | `functional` |
| Sprint | `sprintdata` |
| Vulnerability | `quality` (user-corrected from `vulnerability` because the vulnerability cardType returns enterprise-wide data, not project-specific) |

---

## 11. Cache Operations

### 11.1 Cache endpoints

| Method | Path | Notes |
|---|---|---|
| GET | `/cards/cache/status` | Returns totalEntries, cacheAge, etc. |
| POST | `/cards/cache/invalidate` | **Returns "success" even for fake keys** — never claim cache cleared without verifying totalEntries dropped. |

### 11.2 Convenience scripts

| Script | Purpose |
|---|---|
| `Automation_Prototype/Clear_QA1_Cache.bat` | One-click clear |
| `Automation_Prototype/Clear_QA2_Cache.bat` | |
| `Automation_Prototype/Clear_PROD_Cache.bat` | |
| `Automation_Prototype/clear_qa1_cache.py` | Python equivalent (lets you verify totalEntries before/after) |

---

## 12. Known Quirks & Edge Cases

### 12.1 Umbrella status enrichment (NOT a bug)

The Umbrella CSV often has ~450 rows with `status='-'` (mostly Cisco AnyConnect VPN clients on version `5.1.16.194`). The DB ingest job runs a follow-up API call and enriches these to Off / Encrypted / Open. So:
- CSV shows `status=-` for ~450 rows
- DB shows 0 rows with `status='-'`
- DB's Encrypted/Off counts are ~+597/+135 higher than CSV

**Don't flag this — it's by design.**

### 12.2 SentinelOne `machine_type=server` for AWS WorkSpaces (REAL bug — Prashantha escalation)

68+ AWS WorkSpaces virtual desktops show as `machine_type=server` in `s1_coverage_snapshot` because the underlying OS is Windows Server. But CMDB correctly classifies them as workstations (`cmdb_ci_computer`).

The AI dashboard's workstation Not-Installed bucket filters `s.machine_type IN ('desktop','laptop')`, so these 68 fall out and get flagged as "Not Installed" — false positive.

- 67 of 68 are in S1 Site = "AWS WorkSpaces"
- All have healthy agents (versions 25.1.3.334 / 25.2.6.442)
- Recommended fix: drop the `machine_type` filter from the workstation Not-Installed SQL; trust CMDB classification.

### 12.3 StatusPage tracks 15 of 100 components (NOT a bug)

DB ingests metrics only for 15 specific apps. API has 100 components page-wide. Incidents on the other 85 components won't show in DB — by design.

### 12.4 OpsGenie tracks 4 tagged apps (NOT a bug)

DB only stores metrics for ASO / AEM / RCO_US / crm. The full OpsGenie account has thousands of alerts, but ingest is config-filtered.

### 12.5 Site24x7 ingests 4 monitor types (NOT a bug)

DB tracks only RESTAPI / REALBROWSER / URL / HOMEPAGE (~205 distinct monitors). API has ~14,700 total monitors. The ~13,600 SERVER monitors are intentionally excluded.

### 12.6 `cmdb_workstations_new` vs `cmdb_workstations` (legacy)

- **`cmdb_workstations_new`** = currently maintained, ~5,300 rows active, has `deleted_at` column ✓
- **`cmdb_workstations`** (no `_new`) = legacy, ~21,000 bloated rows, no `deleted_at` ✗

**User directive (22-May-2026): always use the `_new` table.**

### 12.7 `qualys_detections.updated_at` / `qualys_kb.updated_at` / `sam_datadog_metrics.updated_at` are stale

The ingest jobs run successfully every day (verifiable in `import_job_runs`), but those specific `updated_at` columns don't reflect new writes. **Use `import_job_runs` for freshness verification, not table-level `updated_at`.**

Real Qualys data lands in `vulnerability_findings WHERE source IN ('QUALYS_VMDR','QUALYS_WAS')`.
Real Datadog data lands in `application_performance_metrics`.

### 12.8 StatusPage silent-fail (FIXED — but watch for recurrence)

Around 2026-06-01, StatusPage ingest was reporting "success" but adding no new dates (last record stuck at 2026-05-28 for 5 days). Recovered by 2026-06-04. If `MAX(recorded_date)` falls behind by > 1 day even though `import_job_runs` shows success, **suspect silent fail** — verify by checking `MAX(created_at)`.

### 12.9 Site24x7 timeout pattern (intermittent)

Site24x7 ingest job times out periodically (after 1200s). When it times out, DB stops gaining new dates. Watch for: latest `recorded_date` falling behind today − 2 days. Manual rerun usually recovers.

### 12.10 Classifier outliers (intent API)

- `stateprogram` → "page load times of stateprogram" gets `intent='page load times'` (raw echo) instead of normalized `'performance'`. Single-app classifier vocabulary gap.
- Long sentences (`Show vulnerability analysis for high severity vulnerabilities on Linux Server with type OS hosted OnPrem`) — sometimes intent isn't enriched with structured tags.

### 12.11 SentinelOne CSV truncation

Periodically the S1 console export truncates the CSV (e.g., 2026-06-03 exported 5,193 rows when the real count was ~7,100). **Always sanity-check row count vs DB count**; if CSV is dramatically smaller, ask for a re-export.

### 12.12 CSV export folder naming inconsistency

Sometimes files end up in the wrong folder (e.g., June 3 S1 file landed in `June-2/` folder). Always check the `*_<DATE>_*` part of the filename, not the folder name.

### 12.13 Daily-message bookkeeping

- Don't include Site24x7 in Section 2 (it belongs in Section 1)
- Don't include ServiceNow CMDB summary in Section 2
- Use closing phrase exactly: *"All N tools have data in their respective tables. Jobs ran successfully today."*

---

## 13. Credentials Reference

| Type | Where stored | Notes |
|---|---|---|
| Pulse UI (Okta SSO) | `Automation_Prototype/.env` (`APP_USERNAME`, `APP_PASSWORD`) | Same for all 3 envs |
| QA1 DB | inline in scripts: `<REDACTED:DB_USER>` / `<REDACTED:DB_PASSWORD>` @ annotet-dev:5432/data-ingestion | sslmode=require |
| QA2 DB | **pending** | Chasing Sanjay/Chandramouli |
| PROD DB | **not available** (per user) | |
| Site24x7 OAuth | inline (client_id / client_secret / refresh_token) | 1-hr access token TTL |
| OpsGenie API | inline (`GenieKey <REDACTED:OPSGENIE_API_KEY>`) | |
| StatusPage API | inline (`OAuth ATCTT3xFf...`) | Page ID `ylsc03tlm5dq` |
| ServiceNow REST | `.env.servicenow` (<REDACTED:APP_USERNAME> / <REDACTED:APP_PASSWORD>) | **DOES NOT WORK** for REST API (SSO-locked); only the UI login works |

---

## 14. Scripts Inventory

### Top-level (`c:\Users\RLE2016\Desktop\Automation\`)

| Script | Purpose |
|---|---|
| `complex_test_queries.md` | 100-query test catalog for intent-API audit |
| `compare_intent_endpoints.py` ... `_v4.py` | Cross-endpoint intent comparison rounds |
| `intent_36_apps.py`, `_simple.py`, `_full.py` | 36-app intent audits |
| `run_complex_queries_v2intent.py` | 100 complex queries → v2/intent → Excel |
| `fill_kfra_audit*.py` | KFRA vs AI Insights audit (chunked appends) |
| `build_insights_report.py` / `_2way.py` / `_3way.py` / `build_normalization_report.py` | HTML insights reports |
| `build_last100_report.py` | Combined v3+v4 round summary |
| `add_comments.py` | Auto-generates Comments column comparing Response/AI/KFRA |

### Automation_Prototype/tools/

| Script | Purpose |
|---|---|
| `daily_validation_onepager.py` | One-page HTML daily report (5 CSV buckets + 3 APIs) |
| `daily_validation_summary.py` | Console summary |
| `daily_validation_postman_collection.json` | Postman import for API tools |
| `cmdb_vs_umbrella_validation.py` | Cross-source CMDB × Umbrella reconciliation |
| `sentinelone_validation.py` | Full S1 bucket-by-bucket vs DB |
| `sentinelone_breakdown_per_group.py` | Per-OS-group S1 split |
| `umbrella_excel_vs_db_validation.py` | Umbrella CSV vs DB by bucket |
| `sn_validation.py` | ServiceNow CMDB validation |
| `detailed_validation_report.py` | Full 32-KB HTML report |
| `db_*.py` | DB exploration / investigation utilities |
| `DAILY_VALIDATION_RUNBOOK.md` | Authoritative daily runbook |

### Automation_Prototype/smoke_test/

| File | Purpose |
|---|---|
| `validator.py` | QA1-only smoke test runner |
| `validator_env.py` | Multi-env runner (qa1 / qa2 / prod) |
| `queries.txt` | Standard 40-query suite (per-day backups: `queries.txt.<DD>may.bak`) |
| `queries_9tools.txt` | 9-tool regression query set |
| `queries_ops3tools.txt` | Statuspage + Opsgenie + Site24x7 |
| `queries_statuspage_opsgenie.txt` | StatusPage + OpsGenie only |
| `consolidate_runs.py` | Merge multiple per-day runs |
| `compare_qa1_qa2.py` / `compare_qa2_prod.py` / `compare_3way.py` | Pairwise / 3-way diff reports |
| `generate_html_report.py` | HTML smoke report generator |
| `build_3env_smoke_report.py` | Cross-env per-query side-by-side HTML |
| `rerun_failed_queries.py` | Targeted re-run from progress |
| `run_missing_queries.py` | Append delta queries |

### Automation_Prototype/{qa1,qa2,prod}_regression/

Each folder has:
- `run_{env}_regression.py` — driver
- `runs/{DD-MM-YYYY}/_progress.xlsx` — checkpoint
- `runs/{DD-MM-YYYY}/{app}/{Tool}/*.png` — screenshots

### Shared regression code

- `Automation_Prototype/_regression_lib.py` — `build_queue`, `load_done`, `save_progress`, Okta handler, panel capture
- `Automation_Prototype/build_regression_html.py` — Comparison HTML builder
- `Automation_Prototype/compare_regression.py` — Two-env diff
- `Automation_Prototype/consolidate_regression.py` — Aggregator
- `Automation_Prototype/build_phase1_report.py` — Phase-1 status report

---

## 15. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `Page.goto: Target page, context or browser has been closed` | Stale Playwright session / Okta token expired | Delete `session_data/Default/Login Data` lock files; relaunch — script will re-Okta. |
| Smoke run says "Already done: 0" when re-running | `_progress.xlsx` couldn't be read (file lock or schema mismatch) | Stop all running runs; re-test `load_done()` manually; relaunch. |
| Massive client errors on regression | Pulse dashboard slow today; or session-cookie issue | Per memory rule, script auto-refreshes + retries 2x then skips. Relaunch after retries finish — resume picks up only the truly 0-shot rows. |
| StatusPage / Site24x7 DB date stuck | Silent ingest fail (#12.8 / #12.9) | Check `import_job_runs.status` for the day; if "success" but no new `created_at`, escalate to ingest team. |
| Qualys / Datadog DB count not changing | Wrong table (legacy) | Check `import_job_runs` for the tool — if running daily, real data is in `vulnerability_findings` / `application_performance_metrics`. |
| `/cards/cache/invalidate` returns success but cache not clearing | Endpoint lies for fake keys | Verify via `/cards/cache/status` — confirm `totalEntries` actually dropped. |
| QA1 disagreement on regression | Browser session noisier on QA1 today | Memory rule: screenshots = truth, not labels. Open the captured PNGs; if the dashboard shown is good, ignore the TIMEOUT label. |
| Sheet name fails to save in openpyxl | Sheet title has invalid chars (`/`, `\`, `*`, `?`, `[`, `]`, `:`) | Use a clean title (no slashes). |
| Excel encoding error reading CSV | CMDB CSVs are `cp1252` | `pd.read_csv(path, encoding='cp1252')`. |
| CSV parser dies mid-file (`EOF inside string`) | Multi-line quoted cell broken | Use `csv.reader` (more forgiving) or `pd.read_csv(engine='python', on_bad_lines='skip')`. |
| S1 CSV way smaller than usual (~5k vs 7k) | Console export truncated | Ask for fresh export; cross-check vs DB. |

---

## 16. Glossary

| Term | Meaning |
|---|---|
| **Pulse** | Annotet Pulse — the AI observability dashboard product |
| **Bucket** | A category of metric (Sonarqube, Jira, Datadog, Statuspage, etc.) used for query grouping |
| **KFRA** | Key Findings & Recommended Actions — the structured findings section in `/v2/chat/stream` response |
| **AI Insights** | Top 3 LLM-generated insights from `/cards/v1/insights` |
| **MCP** | Model Context Protocol — backend tool routing layer used by Pulse |
| **Card** | A dashboard panel for one app + one card type (e.g., quality, performance) |
| **cardType** | Enum used by `/cards/*` endpoints: functional / quality / operational / performance / sprintdata / vulnerability / umbrella / sentinelone / proofpoint / supportability |
| **Bypass** | When `/v2/intent` skips the LLM and routes the query directly via a regex pattern match |
| **Fuzzy match** | The layer that maps user-typed aliases (`cmdm`, `aem corp`) to canonical project IDs (`schl cmdm`, `aem-corp`) |
| **Out-of-scope** | A query the classifier identifies as not-Scholastic-related (e.g., "weather in Paris") |
| **Smoke test** | 40-query NL audit run via Playwright against the Pulse UI |
| **Regression** | N-template × 36-app screenshot capture across envs for cross-env diff analysis |
| **Tier 1 / Tier 2** | Tier 1 = source-data reconciliation (CSV/API vs DB); Tier 2 = UI ↔ DB presence check |
| **Annotet** | Internal codename for the Pulse data layer |
| **Roaming computer** | An Umbrella term for an AnyConnect-installed device |

---

**Last updated:** 11-June-2026
**Owner:** QA Automation (Satya Sai)
**Source of truth:** This doc supersedes prior runbooks where they conflict. When in doubt about a workflow, check the per-tool runbook in `Automation_Prototype/tools/DAILY_VALIDATION_RUNBOOK.md` for SQL specifics.
