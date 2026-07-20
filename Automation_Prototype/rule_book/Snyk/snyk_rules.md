# Snyk — Verification Rules

## Bucket detection
Queries map to **Snyk** if they contain `snyk` or `vulnerability dependencies` (case-insensitive). Note: server-fleet vulnerabilities go to the **Vulnerabilities** bucket; this one is **dependency** vulnerabilities.

## Query patterns
- `vulnerability dependencies for pmdm` — single-app dependency vulns.
- `compare vulnerability dependencies for cmdm and nwri` — pairwise comparison.

## Slow bucket — extra wait
Snyk responses are heavy charts. The validator gives them an extra **8s cushion** after the AI summary completes (vs 5s for normal buckets).

## What the response looks like

### Single-app queries (e.g., `vulnerability dependencies for pmdm`)
- **Left panel:**
  - Status pill (🟢 GREEN if zero open vulns, 🟡 YELLOW for some, 🔴 RED for many or aging Critical/High).
  - 💡 Quick Insight on overall security posture.
  - "Vulnerability Breakdown" — counts per severity (Critical / High / Medium / Low), often as colored pills.
  - 🔑 Key Dependency Tracking — actionable items per vulnerable package.
- **Right panel:**
  - "Application Information" card.
  - "Code Quality Metrics" letter-grade card (because Snyk views share the SonarQube infrastructure).
  - **Code Quality Trends — Last 8 Sprints — multi-tab line chart**. **Important:** the **2nd tab ("Bug")** is where you confirm the historical vulnerability count trend. The default tab (SonarQube) shows quality, not vulns.
  - Bottom row: 4 metric tiles — Code Coverage / Code Reliability / Code Maintainability / Duplicated Lines.

### Comparison queries (e.g., `compare vulnerability dependencies for cmdm and nwri`)
- **Left panel:**
  - Header "Comparison of Vulnerability Dependencies for A and B".
  - Comparison table — Metric / A / B / Conclusion. Includes Critical Pkgs / High Pkgs / Medium / Low / Total Vulnerable Deps / License Issues / Best Performer.
  - Key insights per app.
  - Recommendations.
- **Right panel:** Side-by-side cards for each app, each with the Code Quality Metrics letter grade card and the Code Quality Trends chart.

## Tool-specific rule — second tab navigation
> **For Snyk, navigate to the second tab of the Code Quality Trends chart to verify the vulnerability count trend.**

The first tab ("SonarQube") shows code-quality scoring history. The second tab ("Bug") shows the vulnerability/bug count over time, which is what matters for Snyk validation. Auto-screenshots already capture both because the chart container scrolls/redraws when tab is switched, but the validator extraction prioritizes the visible tab — so for manual verification, switch tabs.

## What I check
| Check                                    | How                                                            |
|------------------------------------------|----------------------------------------------------------------|
| Critical / High dep counts               | Left-panel breakdown ↔ right-panel Critical Vulnerabilities tile. |
| Status pill consistency                  | Critical = 0 → GREEN; Critical > 0 → must be RED.            |
| Trend direction                          | Switch to "Bug" tab on the right-side chart.                   |
| For comparisons: best performer named   | Should be in the comparison table's Best/Conclusion column.    |

## Cross-env divergence patterns
- `vulnerability dependencies for pmdm` → typically GREEN on both envs (clean projects). Slight wording differences but conclusion aligned.
- `compare vulnerability dependencies for cmdm and nwri` → both envs reach same conclusion on which app is better. Number diffs from different scan freshness.
