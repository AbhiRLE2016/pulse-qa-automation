# Project: Annotet Pulse QA Automation

> Read this file fully before responding to the first user message.
> This is the project-level Claude instruction file. It bootstraps any Claude session with the workflows, conventions, and gotchas accumulated on this project.

---

## 1. What this project is

This workspace supports the **Annotet Pulse** product at Scholastic — an AI-powered observability dashboard that aggregates code quality, defects, vulnerabilities, performance, uptime, security coverage data across 36 applications.

The user owns **QA Automation** for Pulse and runs these recurring workflows:

| Cadence | Workflow |
|---|---|
| Daily | DB validation (8 source-data buckets + 12-tool presence check) + standard message |
| Daily | Smoke test (40 NL queries via Playwright on QA1/QA2/PROD) |
| Periodic | Regression (N templates × 36 apps screenshot capture) |
| On-demand | Intent API audit (compare `/v2/intent` vs `/intent/test` vs `/intent/chat-test`) |
| On-demand | KFRA vs AI Insights audit |

---

## 2. **READ THIS FIRST**

Before answering any non-trivial question, read these three docs in order:

1. **[`README.md`](./README.md)** — comprehensive project reference (envs, swaggers, DBs, workflows, edge cases). **THE master reference.**
2. **[`Automation_Prototype/tools/DAILY_VALIDATION_RUNBOOK.md`](./Automation_Prototype/tools/DAILY_VALIDATION_RUNBOOK.md)** — daily DB validation specifics (SQL queries, filters, message format).
3. **[`Automation_Prototype/WORKSPACE_REFERENCE.md`](./Automation_Prototype/WORKSPACE_REFERENCE.md)** — internal layout of the Automation_Prototype folder.

When the user asks about a workflow, **cite the relevant section number** from the project guide so they can verify.

> 🆕 **First-time user?** If `.env` doesn't exist at the repo root, point the user to **README §0 "Before You Begin"** — it lists every credential (Pulse Okta, QA1/QA2 Postgres, OpsGenie, StatusPage, Site24x7) and source-console access they need to gather before any script will run. Don't try to run scripts on a fresh clone without `.env`.

---

## 3. Workspace layout (after 11-June-2026 reorg)

```
Automation/
├── README.md, CLAUDE.md                  ← top-level docs
├── Automation_Prototype/                  Playwright audit code + runbook
│   ├── smoke_test/, qa1_regression/, qa2_regression/, prod_regression/
│   ├── tools/                            (Daily DB validation scripts)
│   └── rule_book/                        (per-tool global rules)
├── source_csvs/YYYY-MM-DD/               (daily source-data CSVs)
├── scripts/                              (top-level audit scripts)
│   ├── intent_audits/                    (compare_intent_*, build_*_report*)
│   ├── kfra_audits/                      (fill_kfra_audit*, add_comments)
│   └── complex_query_audit/              (run_complex_queries_v2intent.py)
├── reports/                              (audit outputs)
│   ├── intent_audits/
│   ├── kfra_audits/
│   └── complex_queries/
├── docs/, reference/, archive/
```

---

## 4. Identity & user preferences

- The user is **<USER_EMAIL>** — QA Automation owner.
- Prefers **terse, direct responses**. No "Great!", no exec summaries before doing the work, no trailing recaps.
- When something is risky (deleting data, force pushes, destructive shell ops), **confirm before acting**.
- **All routine actions are pre-authorized**: running smoke tests, regression suites, DB queries (read-only), API audits.
- **Doesn't want extra Site24x7 in Section 2** of the daily message (it belongs in Section 1).
- **Doesn't want `cmdb_summary` row** in Section 2 either.
- **Always uses `cmdb_workstations_new`** — never the legacy `cmdb_workstations`.

---

## 5. Critical conventions

### 5.1 Database

| Env | DB host | Credentials |
|---|---|---|
| QA1 | `<DB_HOST_dev>` | env `DB_*` (user `<DB_USER>`) / sslmode `require` |
| QA2 | `<DB_HOST_nonprod>` | env `QA2_DB_*` (user `<DB_USER>` — lowercase only) / sslmode `require` |
| PROD | not available | — |

⚠ **`annotet-dev` IS QA1**, not QA2. **`annotet-nonprod` IS QA2.** Misleading hostnames. Always confirm.

⚠ **Cache tables live in the `annotetreporting` schema**, not `public`. Examples:
- `annotetreporting.user_cache` (~6k rows)
- `annotetreporting.card_cache` (~700 rows)
- `annotetreporting.user_cache_prod` (snapshot)

Always use **`conn.set_session(readonly=True, autocommit=True)`** for safety.

### 5.2 Canonical filters

| Table | Filter |
|---|---|
| `cmdb_workstations_new` | `deleted_at IS NULL AND install_status='Installed'` |
| `cmdb_servers` | `deleted_at IS NULL AND install_status='Installed'` |
| `cmdb_applications` | `deleted_at IS NULL` |
| `umbrella_coverage_snapshot` | `deleted_at IS NULL` |
| `s1_coverage_snapshot` | `deleted_at IS NULL AND machine_type IN ('desktop','laptop','server')` (k8s excluded to match CSV) |

### 5.3 Freshness verification

⚠ **Don't trust `updated_at` on these tables** — they're stale even when ingest jobs succeed:
- `qualys_detections`, `qualys_kb`, `sam_datadog_metrics`

Real Qualys data lives in `vulnerability_findings WHERE source IN ('QUALYS_VMDR','QUALYS_WAS')`.
Real Datadog data lives in `application_performance_metrics`.

**Use `import_job_runs` for ingest freshness**, not table-level updated_at:

```sql
SELECT tool_key, MAX(started_at), MAX(status), SUM(records_imported)
FROM public.import_job_runs WHERE started_at >= CURRENT_DATE GROUP BY tool_key;
```

### 5.4 Endpoints (mcp-client)

| Endpoint | Purpose |
|---|---|
| `POST https://mcp-client-qa1.example.internal/v2/intent` | Production canonical intent extractor |
| `POST /intent/test` | Raw LLM extractor (debug) |
| `POST /intent/chat-test` | Chat-side step-1 classifier (debug) |
| `POST /v2/chat/stream` | Production chat (SSE — has `executive-summary` + `key-findings` = KFRA + tables/charts) |
| `POST /cards/v1/insights` | Top-3 AI Insights per cardType (functional/quality/operational/performance/sprintdata/vulnerability/umbrella/sentinelone/proofpoint/supportability) |
| `POST /cards/cache/invalidate` | ⚠ **Returns success for fake keys** — always verify via `/cards/cache/status` |

### 5.5 Daily message format (exact template)

```
Daily jobs Validation — <DD Month YYYY>

Completed today's daily validation after the jobs ran:

1. Validated against source data (8 buckets):
| Bucket | Source | Source count | DB count | Delta |
| Workstations | ServiceNow CMDB | ... | ... | ... |
| Servers | ServiceNow CMDB | ... | ... | ... |
| Applications | ServiceNow CMDB | ... | ... | ... |
| Umbrella endpoints | Umbrella console | ... | ... | ... |
| SentinelOne endpoints (no k8s) | S1 console | ... | ... | ... |
| OpsGenie (alerts on YYYY-MM-DD) | OpsGenie API | ... | ... | ... |
| StatusPage (incidents on YYYY-MM-DD) | StatusPage API | ... | ... | ... |
| Site24x7 (monitors, latest YYYY-MM-DD) | Site24x7 API | ... | ... | ... |

2. UI ↔ DB check for remaining tools:
| Tool | Table | Rows |
| Qualys | qualys_detections | ... |
| Qualys KB | qualys_kb | ... |
| Qualys WAS | vulnerability_findings (source=QUALYS_WAS) | ... |
| Proofpoint DLP | proofpoint_dlp_endpoints | ... |
| Wiz | vulnerability_findings | ... |
| Silverfort | silverfort_sa_snapshot | ... |
| SN Networking | cmdb_networking_devices | ... |
| Assets Sync | assets | ... |
| SonarQube | code_quality_metrics | ... |
| SonarQube QM | functional_quality_metrics | ... |
| Datadog | sam_datadog_metrics | ... |
| Snyk | sprint_snyk_metrics | ... |
| Jira | sprint_stories | ... |

All N tools have data in their respective tables. Jobs ran successfully today.
```

**Closing line is required and verbatim.**

---

## 6. Known quirks (NOT bugs — don't flag these to the team)

1. **Umbrella ~450 CSV rows have `status='-'`** — Cisco AnyConnect VPN clients. DB ingest enriches them via follow-up API call. CSV "-" → DB Off/Encrypted. **Working as designed.**
2. **OpsGenie tracks 4 apps only** — ASO, AEM, RCO_US, crm. The full OG account has millions of alerts; DB stores per-day metrics for these 4 by config.
3. **StatusPage tracks 15 of 100 components** — DB ingest is config-filtered. Page-wide incidents on the other 85 won't show in DB.
4. **Site24x7 tracks 4 monitor types of 26** — RESTAPI/REALBROWSER/URL/HOMEPAGE only (~205 monitors). The ~13,600 SERVER monitors are excluded.
5. **`recorded_date` = today − 1** is normal for OpsGenie/StatusPage/Site24x7 — ingest pulls "yesterday's full day".

## 7. Known real bugs (worth flagging)

1. **SentinelOne `machine_type=server` for AWS WorkSpaces (Prashantha bug)** — 68+ virtual desktops misclassified, causing false-positive "Not Installed" in workstation bucket. Fix: drop `machine_type` filter from workstation Not-Installed SQL.
2. **StatusPage silent-fail** — happened on 2026-06-01; job reported success but added no new dates for 5 days. Watch for `created_at` not advancing.
3. **Site24x7 intermittent timeouts** — manual reruns usually recover.
4. **`stateprogram` classifier** — "page load times of stateprogram" → intent='page load times' (raw echo) instead of 'performance'. Single app outlier.

---

## 8. Standard commands you'll be asked to run

```powershell
# Daily DB validation
cd Automation_Prototype\tools
python daily_validation_onepager.py

# Smoke test (one env)
cd Automation_Prototype\smoke_test
python validator_env.py qa1   # or qa2, prod

# Smoke 3-env in parallel (separate windows)
python validator_env.py qa1 > "run_qa1_$(Get-Date -Format yyyyMMdd)_smoke.log" 2>&1
python validator_env.py qa2 > "run_qa2_$(Get-Date -Format yyyyMMdd)_smoke.log" 2>&1
python validator_env.py prod > "run_prod_$(Get-Date -Format yyyyMMdd)_smoke.log" 2>&1

# Regression with custom queries
$env:QUERIES_FILE_OVERRIDE = "Automation_Prototype\smoke_test\queries_9tools.txt"
cd Automation_Prototype\qa1_regression
python run_qa1_regression.py

# Resume rule: any row with Screenshots > 0 in _progress.xlsx is skipped on relaunch
# Only 0-shot rows (SKIPPED_CLIENT_ERROR) are retried
# Memory rule: "Screenshots are the source of truth — not labels"
```

---

## 9. Tone / interaction style

- **Be terse.** No prose padding. Lead with the answer or the action.
- When showing data, prefer **markdown tables** (the user prefers them over prose lists).
- For comparisons across envs, **side-by-side tables with ✓/✗ symbols**.
- For failures, **flag the root cause + reproduce steps** — not just the symptom.
- When writing daily messages: use the **exact template** in §5.5. Closing line is verbatim.

---

## 10. Common gotchas

1. **Folder naming** — daily CSVs go into `source_csvs/YYYY-MM-DD/`. Old folders (`21-may`, `June-2`, `june 3`) were renamed during 11-Jun reorg.
2. **Script `OUT` paths** — all moved scripts in `scripts/` have updated absolute paths pointing to `reports/<category>/`. If you copy a script, update its OUT path.
3. **CSV encoding** — CMDB CSVs are `cp1252`; Umbrella/S1 CSVs are `utf-8`. Pandas: `pd.read_csv(path, encoding='cp1252')` for CMDB.
4. **CSV broken row** — if pandas dies with "EOF inside string", use `csv` module (more forgiving) for row count.
5. **CSV truncation** — S1 console exports sometimes truncate. Always cross-check row count vs DB; if vastly smaller, ask for a re-export.
6. **Powershell vs Bash** — this is Windows + PowerShell. Use PowerShell syntax. Avoid Bash conditionals.
7. **`/v2/chat/stream` SSE response** — has 3 sections: `executive-summary` (= UI "Response"), `vulnerability-breakdown`, `key-findings` (= UI "KFRA"). AI Insights are a SEPARATE call to `/cards/v1/insights`.
8. **`session_id` reuse leaks context** — always use a fresh UUID per query when calling `/v2/chat/stream` in audits.
9. **cardType for vulnerability queries** — use `quality`, not `vulnerability`. The `vulnerability` cardType returns enterprise-wide insights ignoring `projectName`.

---

## 11. Memory of the user's specific preferences (learned over many sessions)

- **No emojis in code** unless explicitly requested.
- **Markdown link syntax for file refs**: `[filename.ts](src/filename.ts)`, NOT backticks.
- For broad exploration use the Explore agent. For known files, Read directly.
- For multi-step tasks, use TodoWrite to track progress; mark items completed immediately, never batch.
- When the user types `/<command>`, that's a slash command (skill). Invoke via the Skill tool.
- **Save key insights to memory** — auto-memory directory at `C:\Users\<user>\.claude\projects\<workspace>\memory\`. Each memory has frontmatter with `name`, `description`, `type` (user/feedback/project/reference).
- **Don't add backwards-compatibility hacks** — clean removals preferred.

---

## 12. Where to put new work

| Type | Location |
|---|---|
| New daily CSV | `source_csvs/YYYY-MM-DD/` |
| New audit script | `scripts/<category>/` (intent_audits / kfra_audits / complex_query_audit / NEW category) |
| New audit output | `reports/<category>/` |
| New canonical SQL | `reference/` |
| New runbook / doc | `docs/` or in `Automation_Prototype/tools/` if tool-specific |

---

## 13. Common user-input → action shortcuts

When the user types something casual, recognize these patterns:

| User phrase | What they mean |
|---|---|
| "do the daily job validation" / "daily validation" | Run §6 of project guide — pull source CSVs from `source_csvs/<latest date>/`, run validation, produce daily message |
| "run a smoke test on all envs" / "smoke test on qa1 qa2 prod" | Launch `validator_env.py qa1/qa2/prod` in 3 parallel background jobs |
| "run the smoke test on qa2" | Just QA2 |
| "regression on qa1 qa2 prod" | Launch `run_<env>_regression.py` for all 3 envs in parallel (set `QUERIES_FILE_OVERRIDE` if needed) |
| "regression starts with X tool" | Build a custom queries file (template `for <app>` patterns) → set override → launch |
| "resume the regression" | Just re-launch the same `run_<env>_regression.py` — script auto-skips rows with screenshots already captured |
| "kfra vs ai insights" / "audit kfra" | Use `scripts/kfra_audits/fill_kfra_audit*.py` — append more queries to existing xlsx |
| "intent api audit" / "compare v2/intent and chat-test" | Use `scripts/intent_audits/compare_intent_endpoints*.py` |
| "<MMM N> folder has the files" / "use the june N folder" | Look at `source_csvs/2026-06-NN/` for that day's CSVs |
| "give me the full daily message" | Compose the §5.5 template with today's actual numbers |
| "screenshots viewer" | Build the HTML viewer with all PNGs grouped by query (see `Automation_Prototype/smoke_test/reports/.../Screenshots_Viewer.html` for template) |
| "check what is on db" / "check db" | Query the QA1 Postgres directly (read-only) |
| "validate site24 / opsgenie / statuspage" | API freshness check + per-day API↔DB count comparison |
| "screenshots are the source of truth" | Don't trust label, look at the captured PNGs — a TIMEOUT row with shots is fine |
| "the responses are jumbled" | session_id was reused; re-run with fresh UUIDs per query |
| "remove that column" / "give same format as yesterday" | Match the existing report structure exactly — don't add columns |

---

## 14. Final note

The user maintains an **auto-memory** at `C:\Users\<user>\.claude\projects\<workspace>\memory\` (per-user, not in repo). It tracks long-running preferences and corrections. **Update it when you learn something non-obvious** from the user (e.g., correction to a workflow, a new convention). Format: one `.md` file per memory + a pointer line in `MEMORY.md`.

When in doubt about a workflow detail, **read the project guide** (`README.md`) before guessing. It has the answer for ~95% of questions a new Claude session would face.

---

**Owner:** <USER_EMAIL>
**Last updated:** 11-June-2026
