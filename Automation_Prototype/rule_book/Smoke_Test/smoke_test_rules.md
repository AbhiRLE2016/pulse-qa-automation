# Smoke Test — Runner Rules

## What this is
The daily smoke test loops through ~40 queries from `smoke_test/queries.txt`, hitting all 10 buckets. It's the lightest-weight cross-tool sanity check; deeper per-tool audits live in their own folders.

## Files
| File                          | Purpose                                                                            |
|-------------------------------|------------------------------------------------------------------------------------|
| `validator.py`                | Original QA1-only runner (legacy; still works).                                  |
| `validator_env.py`            | Env-aware runner: `python validator_env.py {qa1|qa2|prod}`.                       |
| `rerun_failed_queries.py`     | Surgical re-run: `python rerun_failed_queries.py <env> <qid1> <qid2> ...`.        |
| `consolidate_runs.py`         | Mirrors `evidence/{env}/{date}/` and `reports/{env}/{date}/` into `runs/{date}/`. |
| `compare_qa2_prod.py`         | 2-way intent comparison report.                                                   |
| `compare_3way.py`             | 3-way (QA1 vs QA2 vs PROD) intent comparison report.                              |
| `generate_html_report.py`     | Per-env HTML smoke report.                                                        |
| `queries.txt`                 | The 40 (or 46) queries the runner exercises. Edit to swap apps.                  |

## Standard sequence (QA2 + PROD)
```bash
cd Automation_Prototype/smoke_test

# 1. Run QA2 + PROD in parallel (two separate browser windows)
python validator_env.py qa2 &
python validator_env.py prod &
wait

# 2. Detect any stuck queries from logs/screenshots, re-run them
python rerun_failed_queries.py qa2 5 15 21       # if QA2 has stuck rows
python rerun_failed_queries.py prod 25 28        # if PROD has stuck rows

# 3. Consolidate into the global runs folder
python consolidate_runs.py 06-05-2026

# 4. Generate the 2-way comparison
python compare_qa2_prod.py 06-05-2026
```

## Standard sequence (3-way with QA1)
```bash
# After QA2 + PROD are done:
python validator_env.py qa1
python rerun_failed_queries.py qa1 <qids if any>
python consolidate_runs.py 06-05-2026
python compare_3way.py 06-05-2026
```

## Querying conventions
- Edit `queries.txt` to swap app names (e.g., change `bookfairs us` to `bookfairs ca` to audit a different app on the same Sonarqube query).
- Lines starting with `#` are comments and ignored.
- Keep section headers (`# ===== Sonarqube =====`, etc.) — they're not parsed but help reviewers.

## Bucket auto-classification
The `BUCKET_MAP` dict in `validator.py` keyword-matches each query line to one of 10 buckets. Keywords are checked in order, so put more specific keywords (`sentinelone`) before more general ones (`sentinel`).

## Slow buckets (extra screenshot wait)
SentinelOne, Umbrella, Snyk, Vulnerabilities, Silverfort. They get an 8s post-summary cushion vs 5s for everything else.

## Threat keywords highlight
Rows whose summary or metric text includes any of:
`threat, infection, infected, malware, blocked, block, ransomware, trojan, exploit, compromised, quarantine, attack, breach, intrusion, phishing`
get `Has Threat = True` and a red highlight in the per-env HTML report. See [Global_rules/05_threat_detection.md](../Global_rules/05_threat_detection.md).

## Outputs and where they land

### Per-env (default writeout from `validator_env.py`)
```
smoke_test/evidence/{env}/{DD-MM-YYYY}/{Bucket}/query_{N}_part{M}_{ts}.png
smoke_test/reports/{env}/{DD-MM-YYYY}/Validation_Report.xlsx
smoke_test/reports/{env}/{DD-MM-YYYY}/Smoke_Test_Report.html
```

### Global (after `consolidate_runs.py`)
```
smoke_test/runs/{DD-MM-YYYY}/qa1/Validation_Report.xlsx
smoke_test/runs/{DD-MM-YYYY}/qa1/Smoke_Test_Report.html
smoke_test/runs/{DD-MM-YYYY}/qa1/evidence/{Bucket}/...
smoke_test/runs/{DD-MM-YYYY}/qa2/...
smoke_test/runs/{DD-MM-YYYY}/prod/...
smoke_test/runs/{DD-MM-YYYY}/comparison/QA2_vs_PROD_Smoke_Comparison.html
smoke_test/runs/{DD-MM-YYYY}/comparison/QA2_vs_PROD_Smoke_Comparison.xlsx
smoke_test/runs/{DD-MM-YYYY}/comparison/QA1_vs_QA2_vs_PROD_Smoke_Comparison.html
smoke_test/runs/{DD-MM-YYYY}/comparison/QA1_vs_QA2_vs_PROD_Smoke_Comparison.xlsx
```

## Audit verdict logic — Chain-of-Thought
For each query:
1. **Extract claims** — split AI summary into sentences, classify each as POSITIVE / NEGATIVE / NEUTRAL based on keyword counts, capture cited numbers.
2. **Extract evidence** — pull labelled values from the metric-card text using three regex patterns (Label: Value%, standalone %s, severity counts).
3. **Run contradiction matrix** — five checks per claim:
   - Qualitative word vs quantitative value (e.g., "high" but value < 80% → DEFECT).
   - Safe-word claim vs vulnerability counts (e.g., "low risk" but 5 Critical → DEFECT).
   - Trend word vs number direction (e.g., "decreased" but 100 → 200 → DEFECT).
   - Positive sentiment vs vulnerability presence → DEFECT.
   - Number cited but not in metric cards → WARNING.
4. **Aggregate** — Defect count > 0 → Defect; else Warning count > 0 → Warning; else Pass.

The full reasoning log is preserved in the `Reasoning Log` column of the Excel report.

## Manual verification workflow
When the auto-detector flags a query as `Defect`, `Warning`, or `Intent Differs`, the human verifier should:
1. Open the per-env HTML report and scroll to that query's row.
2. Click the screenshot links to see the full PNG.
3. Read the AI summary text and the reasoning log side-by-side.
4. Decide: real issue, or auto-detector quirk.
5. If quirk → add to `MANUAL_OVERRIDES` in `compare_qa2_prod.py`.

## When to bump the timeout
The default 120s `AI_SUMMARY_MAX_WAIT` is enough for ~95% of queries. The remaining 5% are the heavy comparison/dashboard queries. If timeouts are common, bump to 180s in the runner config — but more often, the right fix is to use `rerun_failed_queries.py` which already runs at 180s.
