# Cross-Environment Intent Comparison Rules

> How a single query is judged across two or three environments (QA1 / QA2 / PROD). The rule of thumb: **same intent ≠ same data** — we care whether both envs reach the *same conclusion*, not whether they cite the same numbers.

## Two-way (QA2 vs PROD) — the QA2_vs_PROD comparison report

### Decision tree
```
1. Both errored?           → "Both Error"
2. One errored?            → "QA2 Only Error" | "PROD Only Error"
3. Both not configured?    → "Both Not Configured"
4. One not configured?     → "Env Availability Differs"
5. Otherwise:
   a. Compute signal diffs (audit status, color, sentiment, numbers, threat, word overlap, length).
   b. If any diff → "Intent Differs"
   c. Else        → "Intent Matches"
6. Apply MANUAL_OVERRIDES (last-mile).
```

### Signals checked
| Signal             | Severity | False-positive risk                                                                       |
|--------------------|----------|-------------------------------------------------------------------------------------------|
| Audit status       | Med      | High — the contradiction-matrix can flip Pass→Warning based on summary length, not data. |
| Health color (🟢🟡🔴) | High    | Low — color words rarely show up in irrelevant contexts.                                   |
| Sentiment (POS/NEG) | Med    | Med — the keyword-counting approach mis-categorizes mixed-sentiment summaries.            |
| Numeric metrics    | High     | High — regexes pull the wrong number when multiple percentages are mentioned.             |
| Threat keywords    | Med      | High — `block`, `malware` legitimately appear in security-tool output.                   |
| Word overlap (<30%) | Low    | Med — different formatting (ASCII tables vs prose) can lower overlap without changing intent. |
| Summary length (3×) | Low    | Med — verbose vs terse formatting alone can trip this.                                    |

### Number tolerance
Numbers within **10% of each other** are considered "close" (a Match for that specific metric). Anything outside is flagged.

```python
denom = max(abs(a), abs(b), 1)
close = abs(a - b) / denom * 100 <= 10
```

### Manual overrides
Defined in `smoke_test/compare_qa2_prod.py` as `MANUAL_OVERRIDES = { query_text: (forced_verdict, note) }`. Use them when:
- Auto-detected diffs are real but the overall **conclusion** is the same.
- A regex pulled the wrong number (e.g., aging-bucket count instead of total).
- Threat-keyword diff is a false positive (`block` in firewall context).
- Audit-status flip is internal validator quirk, not a real divergence.

The override card still surfaces the original auto-detected signals (dimmed) so reviewers can see what was originally flagged.

## Three-way (QA1 vs QA2 vs PROD) — the 3-way comparison report

### Decision tree
```
1. Any env errored?               → "One or More Errored"
2. All not configured?            → "All Not Configured"
3. Any env not configured?        → "Mixed Configuration"
4. Otherwise compute pairwise diffs:
   a. No diffs at all             → "All Match"
   b. Exactly one env is the odd-one-out for every diff → "Two Match, One Differs"
   c. Otherwise                   → "All Differ"
5. Apply MANUAL_OVERRIDES (treats `Intent Matches` ≈ `All Match`).
```

### "Two Match, One Differs" — odd-env logic
For each diff, if two envs share a value and the third doesn't, that third env is the odd one. If all diffs point to the same odd env (always QA1, or always PROD, etc.), the verdict is `Two Match, One Differs` — and the `Diffs` section names the odd env. Useful for catching:
- A QA2 sync issue where only QA2 is stale.
- A PROD-only outage where QA1/QA2 look fine.
- A QA1-only test fixture that QA2/PROD don't have.

### When all three differ
`All Differ` means each env has materially different data. This usually indicates either:
- Three independent sync timestamps producing three different snapshots (legitimate, especially for security-vuln queries).
- A real cross-env divergence worth investigating.

## Common false-positive overrides (already applied)

| Query                                                                    | Why override                                                                 |
|--------------------------------------------------------------------------|------------------------------------------------------------------------------|
| `Latency times for myscholastic`                                         | Threat-keyword false positive on PROD (`block`).                            |
| `Compare sprint data for cmdm, nwri and core services`                   | Threat-keyword + audit-status false positives, conclusion aligned.          |
| `Incidents for state program`                                            | Audit-status flip is internal; both envs report zero incidents.            |
| `Compare code quality for sfdc and cmdm`                                 | Coverage-% regex picked wrong number; SFDC > CMDM conclusion is identical. |
| `Compare functional quality posture for cmdm and core services`          | Both envs say "Data for cmdm not found"; show same CORE SERVICES snapshot. |
| `Open defects for amazon mq`                                              | Both envs 🟢 GREEN with zero defects; Pass vs Warning is internal flip.    |
| `Show vulnerability analysis for critical severity vulnerabilities on Linux Server with type OS hosted AWS-International` | Both 🟢 GREEN with no vulns. |
| `Show vulnerability analysis for high severity vulnerabilities on Windows Server with type OS hosted OnPrem` | Both 🟡 YELLOW with same 154 total; PROD's 65 was the aging bucket count. |

## Genuine divergences (do NOT override)

| Query                                                                    | Why genuine                                                                  |
|--------------------------------------------------------------------------|------------------------------------------------------------------------------|
| `Compare code quality for sfdc, cmdm and nwri`                           | Different "best app" conclusions across envs — real data difference.        |
| `Page load times for iam services`                                       | Real RED vs YELLOW — `iam-cmdm-integration-app` perf differs across envs.   |
| `SentinelOne dashboard`                                                  | Real endpoint-count difference (6,657 vs 1,450) — different device populations. |
| `Umbrella dashboard`                                                     | PROD endpoint count = 0 vs QA2 = 4,904 — real pipeline / sync issue.       |
| `emergency change requests for kong`                                      | PROD has 1 emergency CHG, QA2 has 0 — real ServiceNow data difference.    |
| `Show vulnerability analysis for critical severity vulnerabilities on Windows Server with type OS hosted OnPrem` | 747 vs 435 critical vulns; both RED but data scope different. |
| `Show vulnerability analysis for high severity vulnerabilities on Windows Server with type OS hosted AWS-Domestic` | 20 vs 13 vulns — real scan-snapshot difference. |

## Output paths
| Report                                              | Location                                                                                     |
|-----------------------------------------------------|----------------------------------------------------------------------------------------------|
| QA2 vs PROD HTML                                    | `runs/{date}/comparison/QA2_vs_PROD_Smoke_Comparison.html`                                  |
| QA2 vs PROD XLSX                                    | `runs/{date}/comparison/QA2_vs_PROD_Smoke_Comparison.xlsx`                                  |
| QA1 vs QA2 vs PROD HTML                             | `runs/{date}/comparison/QA1_vs_QA2_vs_PROD_Smoke_Comparison.html`                           |
| QA1 vs QA2 vs PROD XLSX                             | `runs/{date}/comparison/QA1_vs_QA2_vs_PROD_Smoke_Comparison.xlsx`                           |
