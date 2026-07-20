# Rule Book — Index

Top-level entry point: **[`MASTER_RULEBOOK.md`](MASTER_RULEBOOK.md)** — read this first.

## Folder map

```
rule_book/
├── MASTER_RULEBOOK.md                    ← Workspace-wide playbook (start here)
├── README.md                              ← This file
│
├── Global_rules/                          ← Apply to every audit run
│   ├── 00_global_rules.md                  ← The 14 universal rules (G1–G14)
│   ├── 01_screenshot_capture.md            ← Multi-scroll capture mechanics
│   ├── 02_response_loading.md              ← Loading-indicator polling
│   ├── 03_session_management.md            ← Okta SSO + persistent contexts
│   ├── 04_resume_on_failure.md             ← Resume vs delete; surgical re-runs
│   ├── 05_threat_detection.md              ← Threat-keyword flag rules
│   └── Client_error/
│       ├── Client_error.md                 ← Refresh-and-retry flow
│       ├── Client_error.png                ← Reference image
│       └── Client_error_2.png              ← Reference image (right-up, left-error)
│
├── Smoke_Test/
│   └── smoke_test_rules.md                 ← Daily smoke runner workflow
│
├── Cross_Environment/
│   └── intent_comparison_rules.md          ← QA1 / QA2 / PROD comparison rules
│
├── Sonarqube/
│   ├── sonarqube_rules.md                  ← Per-tool rules
│   └── Sonar-rules                         ← Legacy text file (preserved)
│
├── Jira/
│   └── jira_rules.md
│
├── Datadog/
│   └── datadog_rules.md
│
├── Statuspage/
│   └── statuspage_rules.md                 ← Statuspage / OpsGenie / Site24x7 / SN CHG
│
├── Vulnerabilities/
│   └── vulnerabilities_rules.md            ← Qualys VMDR server-fleet vulns
│
├── SprintData/
│   └── sprint_data_rules.md
│
├── Snyk/
│   └── snyk_rules.md
│
├── Umbrella/
│   └── umbrella_rules.md                   ← Cisco Umbrella DNS
│
├── SentinelOne/
│   └── sentinelone_rules.md
│
└── Silverfort/
    └── silverfort_rules.md                 ← Identity Security (RBAC-restricted)
```

## How to use this rule book

### "I'm running a smoke test" → start with
1. [`MASTER_RULEBOOK.md`](MASTER_RULEBOOK.md) — the 8-step pipeline.
2. [`Smoke_Test/smoke_test_rules.md`](Smoke_Test/smoke_test_rules.md) — exact commands.
3. The relevant per-tool rule sheet for any quirks you hit.

### "A query is stuck or showing loading text" → read
1. [`Global_rules/02_response_loading.md`](Global_rules/02_response_loading.md) — distinguish stuck vs intentional placeholder.
2. [`Global_rules/04_resume_on_failure.md`](Global_rules/04_resume_on_failure.md) — surgical re-run procedure.

### "Got a client error" → read
1. [`Global_rules/Client_error/Client_error.md`](Global_rules/Client_error/Client_error.md).

### "Cross-env comparison flagged something I think is a Match" → read
1. [`Cross_Environment/intent_comparison_rules.md`](Cross_Environment/intent_comparison_rules.md) — common false-positive overrides.

### "I want to add a new tool" → follow this pattern
1. Add a new folder `<NewTool>/` under `rule_book/`.
2. Copy any per-tool rule sheet as a template.
3. Document: bucket detection, response shape (left/right panel), what you check, status thresholds, common false positives, cross-env divergence patterns.
4. Update the `BUCKET_MAP` and `BUCKET_ICON` constants in `smoke_test/validator.py` and `compare_qa2_prod.py`.
5. Add the new bucket to `MASTER_RULEBOOK.md` table.

## Linkage to running code
| Rule sheet                                    | Implemented by                                                          |
|-----------------------------------------------|-------------------------------------------------------------------------|
| Loading polling                                | `validator.py: wait_for_ai_summary`, `LOADING_INDICATORS`               |
| Screenshot capture                             | `validator.py` scroll-detection block; `validator_env.py`               |
| Client error detection                         | `validator.py` and `validator_env.py` `has_client_error` block          |
| Threat keyword flag                            | `validator.py: THREAT_KEYWORDS`                                         |
| Bucket classification                          | `validator.py: BUCKET_MAP`, `classify_bucket`                           |
| Audit contradiction matrix                     | `validator.py: run_contradiction_matrix`, `audit_summary_vs_metrics`    |
| Cross-env intent comparison                    | `compare_qa2_prod.py: compare_row`                                      |
| 3-way comparison                               | `compare_3way.py: compare_three_way`                                    |
| Manual override list                           | `compare_qa2_prod.py: MANUAL_OVERRIDES`                                 |
| Surgical re-run                                | `rerun_failed_queries.py`                                               |
| Consolidation into global folder               | `consolidate_runs.py`                                                   |

Last revised: **2026-05-06**
