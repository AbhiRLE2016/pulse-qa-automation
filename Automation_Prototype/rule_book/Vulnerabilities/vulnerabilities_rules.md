# Vulnerabilities (Qualys VMDR) — Verification Rules

## Bucket detection
Queries map to **Vulnerabilities** if they contain `vulnerabilit` or `remediation` (case-insensitive). Note: Snyk dependency vulns map to the **Snyk** bucket, not this one. Sentinel/Umbrella endpoint security maps to those buckets.

## Query patterns
The smoke set issues 10 vulnerability queries spanning Platform × Severity × Hosting:

```
Show vulnerability analysis for {critical|high} severity vulnerabilities
on {Windows Server | Linux Server} with type OS hosted {OnPrem | AWS-Domestic | AWS-International}
```

## Important — UI dropdown navigation, not separate text queries
Per the global rule [G14](../Global_rules/00_global_rules.md#g14-vulnerability-filters-via-ui-not-text-query), do **not** issue separate queries for each filter combination. Instead:

1. Submit ONE base query.
2. Iterate the **Platform** dropdown (Windows Server / Linux Server).
3. Iterate the **Severity** dropdown (Critical / High / Medium / Low).
4. Iterate the **Hosting** dropdown (OnPrem / AWS-Domestic / AWS-International).
5. Iterate the **Aging** dropdown (< 30 days / 30–60 / 60–90 / > 90).
6. Click **Go** between each filter change.

The smoke runner currently uses one query per combo — this is a known shortcut. The standalone `vuln_filter_capture.py` does the proper UI-iteration approach.

## What the response looks like
- **Left panel:**
  - 📋 Executive Summary with status (🟢 / 🟡 / 🔴) — RED if SLA breaches present, GREEN if zero matching vulns.
  - "Filters: …" recap.
  - 📊 Infrastructure Vulnerability Breakdown — table by Platform/Severity/Aging.
  - 🔑 Key Findings & Recommended Actions — bullets focused on aging, scanner ownership, remediation velocity.
- **Right panel:**
  - "Platform Overview" with selected platform (Windows Server / Linux Server).
  - **Filter strip with multiple tabs** — `Status`, `Vulnerability Type`, `Hosted in`, `Severity`, `Aging`, `30 days`. Each tab updates the visualization.
  - "Current Vulnerability Summary" header card with big total count and severity tiles (Critical / High / Medium tiles).
  - "Vulnerabilities by Hosting Location" stacked bar.
  - "Vulnerabilities by Aging" 4-column bar.
  - "Vulnerability Trends by Criticality & Age" multi-series bar chart.

## What I check
| Check                                            | How                                                                      |
|--------------------------------------------------|--------------------------------------------------------------------------|
| Total Critical / High count in summary vs cards | Right-panel "Current Vulnerability Summary" big number vs claim.        |
| % over 90 days flagged correctly                 | Should match "Vulnerabilities by Aging" bar at >90d position.          |
| SLA-breach claim                                 | If Critical with >30d age exists OR High with >60d age → must be RED.  |
| Remediation velocity                             | Summary cites "X fixed vs Y open" — verify against trend chart.        |
| Filter recap matches selected platform/severity | Left-panel "Filters:" line should echo the query params.                |

## Status thresholds (Qualys SLA)
| Severity | Green                | Yellow              | Red                                            |
|----------|----------------------|---------------------|------------------------------------------------|
| Critical | 0 issues             | < 30 days only      | Any > 30 days OR aging in >90 bucket           |
| High     | 0 issues             | < 60 days only      | Any > 60 days OR aging in >90 bucket           |
| Medium   | < 90 days OK         | 60–90 day items     | > 90 days items                                |
| Low      | Always Green or grey | 90+ days, advisory  | Rarely Red                                     |

## Special — number-extraction pitfalls
The auto-detector frequently misreads numbers from these responses. Common traps:
- Summary cites `77 (10.3%)` over 90 days → regex picks `77` as critical_defects, but actual critical total is `747`.
- Summary cites `65 (42%) approaching SLA` → regex picks `65` as high_defects, but actual high total is `154`.
- The total count is in the right-panel "Current Vulnerability Summary" big number, not always echoed verbatim in the summary text.

When auto-detection flags a Vulnerabilities query as Intent Differs based on a number mismatch, **always cross-check both screenshots** to see if the cited numbers are talking about the same field (total vs aging count vs SLA-breach count).

## Cross-env divergence patterns
- `Critical Windows Server OnPrem` → both envs typically RED but with different total counts (e.g., 747 vs 435). Both being RED = aligned intent. The number diff is real (different scan timestamps) but the **conclusion is aligned**.
- `High Windows Server OnPrem` → frequently both YELLOW with same total (154). If the auto-detector flags a number diff, it's usually picking up the 60-90 day aging count by mistake.
- `Critical Linux AWS-International` → almost always GREEN on both envs (no vulns matching). Override to Match if audit-status flips.
- `High Windows Server AWS-Domestic` → real numeric divergence (20 vs 13) — leave as Intent Differs.
