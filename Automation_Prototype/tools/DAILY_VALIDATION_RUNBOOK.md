# Daily DB Validation — Runbook

**Purpose:** Daily verification that the data flowing into the `data-ingestion` DB matches the source systems. CEO directive: *"validate the DB and source data daily after the jobs run and publish the results."*

**Owner:** QA Automation (Satya Sai)
**Environment:** QA1 (host `<DB_HOST_dev>`, db `data-ingestion`)
**Cadence:** Daily, after the ingest jobs complete (typically by ~3 PM local)

---

## DB connection (read-only)

```python
host="<DB_HOST_dev>"
port=5432
dbname="data-ingestion"
user="<REDACTED:DB_USER>"
password="<REDACTED:DB_PASSWORD>"
sslmode="require"
```

> **Note:** `annotet-dev` is the **QA1** database despite the misleading hostname. QA2 and PROD are separate Postgres instances (QA2 creds pending from Sanjay/Chandramouli; PROD creds not available).

---

## What's validated

8 buckets, organized into two tiers:

### Tier 1 — Validated against source data (exact-count reconciliation)

| Bucket | Source | DB table | Filter |
|---|---|---|---|
| Workstations | ServiceNow CMDB | `cmdb_workstations_new` | `deleted_at IS NULL AND install_status='Installed'` |
| Servers | ServiceNow CMDB | `cmdb_servers` | `deleted_at IS NULL AND install_status='Installed'` |
| Applications | ServiceNow CMDB | `cmdb_applications` | `deleted_at IS NULL` |
| Umbrella endpoints | Umbrella console CSV | `umbrella_coverage_snapshot` | `deleted_at IS NULL` |
| SentinelOne endpoints | S1 console CSV (Full Report) | `s1_coverage_snapshot` | `deleted_at IS NULL AND machine_type IN ('desktop','laptop','server')` |
| OpsGenie alerts | OpsGenie API | `opsgenie_metrics` | per-tag per-day check |
| StatusPage incidents | StatusPage API | `statuspage_metrics` | per-day total_incidents check |
| Site24x7 monitors | Site24x7 API | `site24x7_metrics` | distinct `monitor_id` for ingested types |

### Tier 2 — Presence check only (UI ↔ DB row count)

For tools without direct console/export access, just confirm the DB table has data and the row count is consistent day-over-day:

| Tool | Table |
|---|---|
| Qualys | `qualys_detections` |
| Qualys KB | `qualys_kb` |
| Proofpoint DLP | `proofpoint_dlp_endpoints` |
| Wiz | `vulnerability_findings` |
| Silverfort | `silverfort_sa_snapshot` |
| SN Networking | `cmdb_networking_devices` |
| Assets Sync | `assets` |
| SonarQube | `code_quality_metrics` |
| SonarQube QM | `functional_quality_metrics` |
| Datadog | `sam_datadog_metrics` |
| Snyk | `sprint_snyk_metrics` |
| Jira | `sprint_stories` |

---

## Tier 1 SQL queries

### 1. ServiceNow CMDB (workstations / servers / applications)

```sql
SELECT 'workstations' AS bucket, COUNT(*) AS db_count
FROM public.cmdb_workstations_new
WHERE deleted_at IS NULL AND install_status='Installed'

UNION ALL
SELECT 'servers', COUNT(*)
FROM public.cmdb_servers
WHERE deleted_at IS NULL AND install_status='Installed'

UNION ALL
SELECT 'applications', COUNT(*)
FROM public.cmdb_applications
WHERE deleted_at IS NULL;
```

**Source count:** From ServiceNow CSV exports (`cmdb_ci_computer.csv`, `cmdb_ci_server.csv`, `cmdb_ci_appl.csv`).
**Expected delta:** ±10 rows day-to-day is normal.

### 2. Umbrella

```sql
SELECT COUNT(*) FROM public.umbrella_coverage_snapshot WHERE deleted_at IS NULL;
```

**Source count:** Cisco Umbrella console export → Deployments → Roaming Computers → Export CSV.
**Expected delta:** ±5 rows is normal.

### 3. SentinelOne

```sql
SELECT COUNT(*) FROM public.s1_coverage_snapshot
WHERE deleted_at IS NULL AND machine_type IN ('desktop','laptop','server');
```

**Source count:** S1 console → Sentinels → Export Full Report.
**Expected delta:** ±10 rows is normal.

> **Why the machine_type filter:** the CSV intentionally excludes Kubernetes nodes (`machine_type='kubernetes node'`). DB has ~259 k8s nodes that won't appear in the CSV. Filter must match.

---

## Tier 1 API checks

### OpsGenie (`tag-filtered per-day exact match`)

**Auth:** Header `Authorization: GenieKey <REDACTED:OPSGENIE_API_KEY>`

**4 tracked tags** (set by ingest config):

| DB `tag` | DB `app_name` | Real-world app |
|---|---|---|
| ASO | aso_tcb | Scholastic Store Online / Teacher Store Online |
| AEM | aem-corp | Corporate AEM |
| RCO_US | reading clubs online us | Reading Clubs Online US |
| crm | sfdc | Salesforce CRM |

**Daily check — for each tag, on the DB's latest recorded_date:**

```sql
-- DB side
SELECT tag, total_alerts
FROM public.opsgenie_metrics
WHERE recorded_date = (SELECT MAX(recorded_date) FROM public.opsgenie_metrics)
ORDER BY tag;
```

**API side** (one call per tag, using Unix milliseconds for the day in UTC):

```
GET https://api.opsgenie.com/v2/alerts/count
  ?query=tag:<TAG> createdAt>=<START_MS> createdAt<=<END_MS>
```

**Expected:** API count = DB count exactly for each tag.

> **Timestamp gotcha:** `createdAt>=ms` uses **Unix milliseconds in UTC**. Make sure you compute the right year — 2026-05-01 UTC = `1777593600000`, not `1746057600000` (which is 2025).

### StatusPage (`per-day incidents`)

**Auth:** Header `Authorization: OAuth <statuspage_key>`

```sql
-- DB side
SELECT SUM(total_incidents) FROM public.statuspage_metrics
WHERE recorded_date = (SELECT MAX(recorded_date) FROM public.statuspage_metrics);
```

**API side:**

```
GET https://api.statuspage.io/v1/pages/ylsc03tlm5dq/incidents?page=1&per_page=100
```

Count incidents where `created_at[:10] == DB latest recorded_date`.

**Expected:** API count = DB count for the day (in current example: both are 0 on 2026-05-20).

> **Subset note:** DB only tracks 15 apps out of 100 components on the public StatusPage. Page-wide API totals will always exceed DB totals because incidents on untracked components are filtered. The per-day check is still valid because most days have 0 incidents.

### Site24x7 (`monitor count + freshness`)

**Auth:** 2-step — refresh OAuth token, then use Bearer.

```python
# Step 1: refresh token
POST https://accounts.zoho.com/oauth/v2/token
  client_id=<REDACTED:SITE24X7_CLIENT_ID>
  client_secret=<REDACTED:SITE24X7_CLIENT_SECRET>
  refresh_token=<REDACTED:SITE24X7_REFRESH_TOKEN>
  grant_type=refresh_token

# Step 2: list monitors
GET https://www.site24x7.com/api/monitors
  Authorization: Zoho-oauthtoken <access_token>
  Accept: application/json; version=2.0
```

```sql
-- DB side
SELECT COUNT(DISTINCT monitor_id) FROM public.site24x7_metrics;
SELECT MAX(recorded_date) FROM public.site24x7_metrics;  -- expect: yesterday
SELECT MAX(updated_at) FROM public.site24x7_metrics;     -- expect: today (job ran)
```

**Subset note:** Site24x7 API returns ~14,770 monitors total. DB ingests only 4 monitor types: `RESTAPI`, `REALBROWSER`, `URL`, `HOMEPAGE` (~205 distinct monitor IDs). The other ~13,640 SERVER monitors and 22 other types are not ingested. Don't compare totals — only the 4 tracked types.

> **Why DB.recorded_date = yesterday:** Site24x7 ingest pulls "yesterday's full-day availability" each morning. So latest `recorded_date` = today − 1 day is normal/correct.

---

## Tier 2 simple presence check

```sql
-- For each Tier 2 table, just verify rows exist:
SELECT 'qualys' AS tool, COUNT(*) AS rows FROM public.qualys_detections
UNION ALL SELECT 'qualys_kb', COUNT(*) FROM public.qualys_kb
UNION ALL SELECT 'proofpoint_dlp', COUNT(*) FROM public.proofpoint_dlp_endpoints
UNION ALL SELECT 'wiz', COUNT(*) FROM public.vulnerability_findings
UNION ALL SELECT 'silverfort', COUNT(*) FROM public.silverfort_sa_snapshot
UNION ALL SELECT 'sn_networking', COUNT(*) FROM public.cmdb_networking_devices
UNION ALL SELECT 'assets_sync', COUNT(*) FROM public.assets
UNION ALL SELECT 'sonarqube', COUNT(*) FROM public.code_quality_metrics
UNION ALL SELECT 'sonarqube_qm', COUNT(*) FROM public.functional_quality_metrics
UNION ALL SELECT 'datadog', COUNT(*) FROM public.sam_datadog_metrics
UNION ALL SELECT 'snyk', COUNT(*) FROM public.sprint_snyk_metrics
UNION ALL SELECT 'jira', COUNT(*) FROM public.sprint_stories;
```

> **Watch out:** Don't trust `updated_at` on `qualys_detections` / `qualys_kb` / `sam_datadog_metrics` for freshness — those columns are stale even when the ingest jobs are running. The jobs land data via other update paths. **Use `import_job_runs` to verify ingest job freshness instead:**

```sql
SELECT tool_key, MAX(started_at) AS last_run, COUNT(*) FILTER (WHERE status='success') AS successes_today
FROM public.import_job_runs
WHERE started_at >= CURRENT_DATE
GROUP BY tool_key ORDER BY tool_key;
```

---

## Known design quirks (NOT bugs)

### Umbrella status enrichment
- CSV has ~450 rows with `status='-'` and `lastSyncStatus='-'` (Cisco AnyConnect VPN clients where console couldn't determine state at export time, mostly AnyConnect version `5.1.16.194`)
- DB has 0 rows with `-` status — the ingest job enriches them via a follow-up API call. Maps to: ~319 Off + ~132 Encrypted + 1 Open.
- **Don't flag this as a bug.**

### OpsGenie is filtered to 4 tagged apps
- DB only stores metrics for ASO, AEM, RCO_US, crm
- OpsGenie API has 4.5M+ alerts total. Don't compare API global count to DB.

### StatusPage is filtered to 15 components
- DB ingests metrics for 15 of 100 public-page components
- Most days have 0 incidents → both sides show 0. Exact match is normal.

### Site24x7 is filtered to 4 monitor types
- DB ignores SERVER (13,639), PLUGIN, IISSERVER, SQLSERVER, etc.
- Only RESTAPI/REALBROWSER/URL/HOMEPAGE go in.

---

## Known bug — SentinelOne workstation false-positives

**Issue raised by Prashantha (20-May):** 68 Windows workstations flagged as "S1 Not Installed" in the AI dashboard, but they actually have healthy S1 agents (versions 25.1.3.334 / 25.2.6.442).

**Root cause:**
- These 68 are **AWS WorkSpaces** (Amazon's virtual desktop service) running **Windows Server** OS (BYOL licensing)
- CMDB classifies them as workstations (`ci_class='Computer'`, in `cmdb_ci_computer`)
- S1 reports `machine_type='server'` (derived from OS family)
- Dashboard's workstation Not-Installed bucket filters `s.machine_type IN ('desktop','laptop')` → these 68 are excluded
- 67 of 68 are in S1 Site = "AWS WorkSpaces", Group = "All Workspaces" (strongest signal that they're virtual desktops)

**Impact:**
- Workstations Not Installed: 229 → should be **161**
- 68 false positives (29.7% of bucket)
- Would re-bucket as: 58 Compliant + 10 Version Outdated

**Recommended fix:**
Drop the `machine_type IN ('desktop','laptop')` filter from the workstation Not-Installed SQL. Trust CMDB classification.

---

## Daily workflow

### Manual (current)

1. Save today's CSVs to `c:\Users\RLE2016\Desktop\Automation\<DD>-<MMM>\` :
   - `<D>May_Umbrella.csv` (Umbrella console)
   - `<D>May_Sentinels_Full_Report_*.csv` (S1 console)
   - `cmdb_ci_computer.csv` (SN — workstations)
   - `cmdb_ci_server.csv` (SN — servers)
   - `cmdb_ci_appl.csv` (SN — applications)

2. Run the validator script:
   ```
   python Automation_Prototype/tools/daily_validation_onepager.py
   ```
   Outputs HTML report to `Automation_Prototype/tools/reports/daily_onepager_<DD-MM-YYYY>.html`

3. Verify the API tools via Postman collection (already imported):
   `Daily DB Validation — APIs` collection
   - 1.1 Refresh Site24x7 token → 1.2 List monitors
   - 2.2 OpsGenie alert count by tag + day
   - 3.1 StatusPage incidents list

4. Compose the daily message (use the template at the bottom of this doc).

### Automation idea (future)

The script `daily_validation_onepager.py` already pulls all 5 Tier-1 buckets from DB and the 3 API tools. To fully automate:

1. **Auto-fetch CSVs** — currently manual. Options:
   - ServiceNow REST API (blocked by SSO unless we get a service account)
   - Cisco Umbrella reporting API (need API key from admin)
   - SentinelOne API (need OAuth service account from S1 admin)
2. **Schedule the script** to run daily at 4 PM via Windows Task Scheduler
3. **Auto-send the daily message** via Outlook/Graph API or as a Teams notification
4. **Auto-publish the HTML report** to a shared SharePoint site or internal status page

---

## Daily message template

```
Subject: Daily jobs Validation — <DD MMM YYYY>

Completed today's daily validation after the jobs ran:

1. Validated against source data (X buckets):

| Bucket | Source | Source count | DB count | Delta |
|---|---|---|---|---|
| Workstations | ServiceNow CMDB | A | B | C |
| Servers | ServiceNow CMDB | A | B | C |
| Applications | ServiceNow CMDB | A | B | C |
| Umbrella endpoints | Umbrella console | A | B | C |
| SentinelOne endpoints | S1 console | A | B | C |
| OpsGenie (alerts on <DD-MM-YYYY>) | OpsGenie API | A | B | C |
| StatusPage (incidents on <DD-MM-YYYY>) | StatusPage API | A | B | C |
| Site24x7 (monitors, latest date <DD-MM-YYYY>) | Site24x7 API | A | B | C |

2. UI ↔ DB check for remaining tools:

Since I don't have direct console/export access for these tools, I cross-checked the data shown in the UI with the previous day data and the corresponding DB tables and confirmed records are present:

| Tool | Table | Rows |
|---|---|---|
| Qualys | qualys_detections | X |
| Qualys KB | qualys_kb | X |
| ... (the 12-tool list) ... |

All N tools have data in their respective tables. Jobs ran successfully today.

Thanks,
Satya Sai
```

---

## Key files

| File | Purpose |
|---|---|
| `tools/daily_validation_onepager.py` | Generates the daily HTML one-pager (DB + API queries) |
| `tools/daily_validation_postman_collection.json` | Postman collection — import once, click to validate APIs |
| `tools/reports/daily_onepager_<DD-MM-YYYY>.html` | Day's report output |
| `umbrella_sql_queries.txt` | Canonical Umbrella dashboard SQL |
| `sentinelone_sql_queries.txt` | Canonical S1 dashboard SQL (FINAL REPRODUCER section) |
| `tools/sentinelone_validation.py` | Per-bucket S1 vs DB validation |
| `tools/sentinelone_breakdown_per_group.py` | Per-OS-group S1 breakdown |
| `tools/cmdb_vs_umbrella_validation.py` | Cross-source CMDB × Umbrella reconciliation |
| `tools/umbrella_excel_vs_db_validation.py` | Per-bucket Umbrella vs DB |
| `tools/detailed_validation_report.py` | Full bucket-by-bucket HTML report |

---

## Credentials reference

| System | Where stored |
|---|---|
| QA1 Postgres | inline in `daily_validation_onepager.py` (<REDACTED:DB_USER> / `<REDACTED:DB_PASSWORD>`) |
| Site24x7 OAuth | inline (client_id, client_secret, refresh_token) |
| OpsGenie API | inline (`GenieKey <REDACTED:OPSGENIE_API_KEY>`) |
| StatusPage API | inline (`OAuth ATCTT3xFf...`) |
| ServiceNow SSO | `.env.servicenow` (<REDACTED:APP_USERNAME> / <REDACTED:APP_PASSWORD>) — does NOT work for REST API due to SSO restriction |
| QA2 Postgres | **pending** (chasing Sanjay/Chandramouli) |
| PROD Postgres | **not available** (per user, "prod credentials i wont get") |
