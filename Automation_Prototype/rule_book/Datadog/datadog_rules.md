# Datadog — Verification Rules

## Bucket detection
Queries map to **Datadog** if they contain any of: `latency`, `page load`, `performance` (case-insensitive).

## What the response looks like

### Latency queries (e.g., `Latency times for myscholastic`)
- **Left panel:**
  - Status (🟢 / 🟡 / 🔴) with one-line summary citing P95 latency in ms vs threshold.
  - 💡 Quick Insight on the worst-degrading service.
  - "Service Performance Breakdown" — table of services with P95 latency, % change vs prior period, status flag per row.
  - "Key Findings & Recommended Actions" — bulleted action items.
- **Right panel:**
  - "Application Information" card.
  - "Performance Metrics" card with the headline P95 number in big orange text (e.g., `2982ms`).
  - "Page Load Time Trend — Weekly (Last 8 Weeks)" bar chart.
  - Sometimes "Table 1" at the bottom.

### Page-load queries (e.g., `Page load times for iam services`)
Same shape as latency, but the bar chart shows page-load times instead of APM latency.

### Comparison queries (e.g., `Compare latency times for sfdc and core services`)
- **Left panel:** "Comparison of A vs B Core Latency" table with Metric / Median / 95th Percentile / Avg Response Time, plus key insights and recommended actions.
- **Right panel:** "Performance Rankings" with "Service Latency Trend (12 Weeks)" line chart for the apps being compared.

## What I check
| Check                                            | How                                                                  |
|--------------------------------------------------|----------------------------------------------------------------------|
| P95 ms in summary matches headline card         | Right-panel `Performance Metrics` orange number.                     |
| Status color matches threshold                   | Green ≤ 300ms backend / 2500ms RUM; Yellow ≤ thresholds; Red > thresholds. |
| Worst-degrading service named                    | Summary "Quick Insight" should call out a specific service+%.        |
| Trend direction (improving / degrading)          | Bar chart pattern should match summary's trend claim.                |

## Status thresholds
| Tier         | Backend P95 latency | RUM page load |
|--------------|---------------------|---------------|
| 🟢 GREEN      | ≤ 300 ms             | ≤ 2,500 ms    |
| 🟡 YELLOW     | 300 ms – 500 ms      | 2,500 – 4,000 ms |
| 🔴 RED        | > 500 ms             | > 4,000 ms    |

The validator captures the claim, the threshold, and the cited number — if "high" claim ↔ low number, → Defect.

## Special — slow load
Datadog responses sometimes hit the 120s timeout because the heavy line chart re-renders multiple times. The captured text is usually still complete though. If the body has a real status color and full breakdown, do **not** re-run, even if the runner logged a timeout.

## Cross-env divergence patterns
- `Latency times for myscholastic` → expect different P95 values across envs because each env runs separate workloads. Same intent (latency analysis), different data. The threat-keyword false positive on PROD (`block` from rate-limited requests) often trips a Threat mismatch — that's an override candidate.
- `Page load times for iam services` → frequently a real divergence; QA2 and PROD often classify differently (RED vs YELLOW) because the iam-cmdm-integration-app is a known hotspot and its perf differs across envs. **Genuine intent-differs**, do **not** override.
- `Compare latency times for sfdc and core services` → conclusion (which app is faster) usually matches across envs.
