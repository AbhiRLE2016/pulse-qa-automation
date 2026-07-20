# Automation Prototype — Workspace Reference

**Purpose:** Central reference for all automation audit workflows in this workspace. Each category (smoke test, sonarqube, jira, umbrella, sentinelone, db) lives in its own top-level folder. Scripts + reports + data for that category are grouped together.

**Target Application:** Annotet Pulse (AI-powered dashboard for quality/defects/incidents/vulnerabilities insights)

**Environments:**
- QA1: `https://pulse.example.internal`
- QA2: `https://pulse.example.internal`

**Auth:** Okta 2-step SSO. Credentials in the root `.env`:
```
APP_USERNAME=...
APP_PASSWORD=...
```

**DB Credentials:** `node_modules/DB_details.env` (AWS RDS PostgreSQL 17.6, SSL required)

---

## Workspace Layout (2026-04-24 reorganization)

```
Automation_Prototype/
│
│  === ROOT (shared across all workflows) ===
├── .env                          # App login credentials
├── apps.txt                      # Master list of 36 applications
├── inspect_dom.py                # DOM inspector utility (shared)
├── WORKSPACE_REFERENCE.md        # THIS FILE
├── node_modules/                 # DB creds live in DB_details.env here
├── rule_book/                    # Global + per-tool rules (Client_error, etc.)
├── session_data/                 # Playwright persistent session for QA1
├── session_data_qa2/             # Playwright persistent session for QA2
├── package.json, package-lock.json
│
│  === smoke_test/ ===   Daily smoke test across 10 buckets
├── smoke_test/
│   ├── validator.py                    # Main runner
│   ├── generate_html_report.py         # HTML dashboard generator
│   ├── queries.txt                     # Daily query list (swap app names as needed)
│   ├── run_missing_queries.py          # Append queries to existing report
│   ├── test_screenshots.py             # Single-query screenshot tester
│   ├── evidence/{DD-MM-YYYY}/{Bucket}/ # Daily screenshots by bucket
│   └── reports/{DD-MM-YYYY}/           # Excel + HTML reports per day
│
│  === sonarqube/ ===   Sonarqube intelligent audits
├── sonarqube/
│   ├── sonarqube_audit.py                  # Standard: one query per app
│   ├── sonarqube_consistency_audit.py      # 3 apps × 15 vars + rest × 3
│   ├── sonarqube_21_04_2026_audit.py       # Dated run (144 queries)
│   ├── generate_sonar_report.py            # Report generator v1
│   ├── generate_sonar_report_v2.py         # Offline from raw data (recommended)
│   ├── rebuild_comparison_verified.py      # Manual verification rebuild
│   ├── add_v1v2v3_comparison.py            # V1/V2/V3 consistency enrichment
│   └── runs/{DD-MM-YYYY}/{app_slug}/       # Screenshots + reports by date
│
│  === jira/ ===   Jira New Scheduler audits + QA1 vs QA2 comparison
├── jira/
│   ├── jira_new_scheduler_audit.py         # QA1 runner
│   ├── jira_new_scheduler_qa2_audit.py     # QA2 runner
│   ├── compare_qa1_qa2_jira.py             # Automated intent comparison
│   ├── qa1_vs_qa2_verified.py              # Verified-from-screenshots version
│   ├── QA1_vs_QA2_Jira_Comparison.html     # Cross-env report
│   ├── QA1_vs_QA2_Jira_Comparison.xlsx
│   ├── runs_qa1/{app_slug}/{query_type}/   # QA1 screenshots + raw data
│   └── runs_qa2/{app_slug}/{query_type}/   # QA2 screenshots + raw data
│
│  === umbrella/ ===   Umbrella-specific data + queries
├── umbrella/
│   ├── Umbrella_queries.txt                # DB queries for Umbrella metrics
│   └── runs/{DD-MM-YYYY}/{filter}/         # Screenshots per endpoint filter
│
│  === sentinelone/ ===   SentinelOne-specific data + queries
├── sentinelone/
│   ├── sentinel_only.py                    # Runs only SentinelOne portion
│   ├── S1_queries.txt                      # DB queries for SentinelOne metrics
│   └── runs/{DD-MM-YYYY}/{filter}/         # Screenshots per endpoint filter
│
│  === umbrella_sentinel/ ===   Combined workflow (scripts run both dashboards)
├── umbrella_sentinel/
│   ├── umbrella_sentinel_audit.py          # Runs both dashboards × 4 filters
│   ├── debug_dropdown.py                   # DOM debugging utility
│   ├── crop_chips.py                       # Crop Compliance Summary + filter chips
│   ├── generate_umbrella_sentinel_report.py # Combined audit report
│   ├── Umbrella_SentinelOne_Audit_Report.html
│   ├── Umbrella_SentinelOne_Audit_Report.xlsx
│   └── _crops/                             # Cropped screenshots
│
│  === db/ ===   Database utilities (AWS RDS PostgreSQL)
└── db/
    ├── test_db_connection.py               # Verify DB access
    ├── test_queries.py                     # Test provided queries
    ├── db_fetch_all_filters.py             # Fetch all 8 filter counts
    └── db_counts.json                      # Last DB fetch results
```

---

## How to Run Each Workflow

### Smoke Test (daily)
```bash
cd Automation_Prototype/smoke_test
python validator.py
```
Edit `queries.txt` first — swap app names across 10 buckets as needed.

### Sonarqube standard audit
```bash
cd Automation_Prototype/sonarqube
python sonarqube_audit.py
python generate_sonar_report_v2.py   # offline report from raw data
```

### Sonarqube consistency audit (3 special apps × 15 variations)
```bash
cd Automation_Prototype/sonarqube
python sonarqube_consistency_audit.py
```

### Jira QA1 audit
```bash
cd Automation_Prototype/jira
python jira_new_scheduler_audit.py
```
Then in `runs_qa1/` run `audit_jira.py` to generate report.

### Jira QA2 audit
```bash
cd Automation_Prototype/jira
python jira_new_scheduler_qa2_audit.py
```
Then in `runs_qa2/` run `audit_jira_qa2.py`.

### QA1 vs QA2 Intent Comparison
```bash
cd Automation_Prototype/jira
python qa1_vs_qa2_verified.py
```

### Umbrella + SentinelOne filter audit
```bash
cd Automation_Prototype/umbrella_sentinel
python umbrella_sentinel_audit.py
python crop_chips.py                          # Crop Compliance cards + chips
python generate_umbrella_sentinel_report.py   # Final report
```

### SentinelOne only
```bash
cd Automation_Prototype/sentinelone
python sentinel_only.py
```

### DB counts for all 8 filter views
```bash
cd Automation_Prototype/db
python db_fetch_all_filters.py
```

---

## Path Conventions (post-reorganization)

- Scripts in category folders use `BASE_DIR = Path(__file__).resolve().parent` (the category folder itself).
- For **shared root-level resources** (`.env`, `apps.txt`, `session_data/`, `node_modules/`), scripts use `BASE_DIR.parent / "..."`.
- For **category-internal data** (`runs/`, `evidence/`, `reports/`), scripts use `BASE_DIR / "runs"`.
- Category folder names inside scripts:
  - Sonarqube: `runs/`
  - Jira: `runs_qa1/`, `runs_qa2/`
  - Umbrella: `runs/`
  - SentinelOne: `runs/`
  - Smoke test: `evidence/`, `reports/`

---

## Status Classifications (quick reference)

### Sonarqube
| Status | Meaning |
|--------|---------|
| MATCH | AI + cards consistent |
| MISMATCH | Coverage diff > 5% or major contradiction |
| Not Configured | "No SonarQube data available" response |
| Status Unknown | AI returned "Status unknown" |
| Status Error | Wrong dashboard loaded |

### Jira
| Status | Meaning |
|--------|---------|
| MATCH | Left insights align with Production Defect cards |
| MISMATCH | AI claims Production critical that cards show 0 |
| Not Configured | Jira integration not configured |
| Env Availability Differs | Configured differently between QA1/QA2 |

### Cross-env (QA1 vs QA2)
| Verdict | Meaning |
|---------|---------|
| Intent Matches | Same verdict color + comparable numbers |
| Intent Differs | Verdict flipped or significant number divergence |
| Env Availability Differs | Only one env has the app configured |

---

## Persistent Rules (saved in MEMORY.md)

1. **Screenshots = source of truth** — Always verify flagged entries via screenshot before reporting; text extraction often fails timing-wise.
2. **Missing metric on one side = MATCH** — Don't flag as INCOMPLETE.
3. **One row per query in output** — Consolidate per query, not per metric.
4. **Coverage diff > 5% = MISMATCH** — Threshold for clear divergence.
5. **Wrong dashboard = "Status Error"** — Not "Wrong Dashboard Loaded".
6. **Client error = refresh & retry** — All audit scripts must handle this per Global rule book.
7. **Not Configured is neutral** — Not flagged as a mismatch or failure.

---

## Umbrella + SentinelOne Filter Audit (endpoint dropdown)

The UI dropdown at top-right of visualization panel is a **native `<select>` element** with class containing `ScopeSelect`. Use:
```python
page.locator('select[class*="ScopeSelect"]').first.select_option(value='windows')
```

Values: `all`, `windows`, `macos`, `linux`.

Four filter captures per dashboard × 2 dashboards = 8 screenshot sets.

Each filter has:
- **Compliance Summary** cards: Compliant / Ver. Outdated / Not Installed / Inactive / Decomm / No CMDB Match
- **Non-Compliant Workstations** filter chips: same counts, should match exactly (All chip = sum of non-compliant categories)

---

## DB (AWS RDS PostgreSQL)

**Host:** `<DB_HOST_dev>:5432` (SSL required)

**Relevant tables (schema = `public`):**

Umbrella:
- `umbrella_compliance_summary` — aggregate per sync_run_id (no OS breakdown)
- `umbrella_cmdb_compliance` — per-device status, has `cmdb_os_type`
- `umbrella_roaming_computers` — device records, has `os_type`, `last_sync`
- `umbrella_agent_versions`, `umbrella_networks`, `umbrella_destination_lists`, etc.

SentinelOne:
- `v_s1_compliance_latest` — materialized view, has `cmdb_os_type`, `compliance_status`
- `sentinelone_agents` — raw agent list, has `os_type`, `last_active_date`, `machine_type`, `raw_payload` (JSONB)
- `sentinelone_compliance_summary`, `sentinelone_cmdb_compliance`, etc.

Shared:
- `cmdb_workstations` — used for CMDB match check, has `computer_name`, `is_active`, `is_kiosk`

**Always use latest `sync_run_id`** (dynamic via `MAX(sync_run_id)`), not hardcoded.

**OS filter values:**
- `v_s1_compliance_latest.cmdb_os_type`: `windows`, `macos`, `linux`, `unknown`, NULL
- `umbrella_roaming_computers.os_type`: `windows`, `macos`, `unknown`
- `umbrella_cmdb_compliance.cmdb_os_type`: `windows`, `macos`, NULL

---

## HTML Report Theme (Annotet dark indigo/purple)

```css
--bg: #0f1117        /* deep background */
--surface: #1a1d27
--accent: #818cf8        /* primary indigo */
--accent-light: #a5b4fc
--green: #34d399         /* MATCH */
--red: #f87171           /* MISMATCH */
--orange: #fbbf24        /* Warning/Unknown */
--grey: #94a3b8          /* Not configured */
Header: linear-gradient(135deg, #1e1b4b 0%, #312e81 50%, #4338ca 100%)
```

Every report includes: KPI cards, Items Requiring Attention section, Full table, optional Screenshot modal viewer.

---

## When Starting a Fresh Session

1. Read this file first.
2. Check `MEMORY.md` in the Claude projects memory folder for user preferences.
3. Check `rule_book/` for any updated policies.
4. Identify the category of work (smoke test / sonarqube / jira / umbrella / sentinelone / db / cross-env comparison).
5. Navigate to the corresponding category folder — scripts are self-contained there.

---

Last reorganized: **2026-04-24**
