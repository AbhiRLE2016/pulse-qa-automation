# Sprint Data — Verification Rules

## Bucket detection
Queries map to **SprintData** if they contain `sprint data` or `sprint dashboard` (case-insensitive).

## Query patterns
- `Sprint data for teachables` — single-team query.
- `Compare sprint data for cmdm and sfdc` — two-team comparison.
- `Compare sprint data for cmdm, nwri and core services` — three-team comparison.
- `show me the overall sprint dashboard` — multi-team dashboard view (placeholder response on the left).

## What the response looks like

### Single-team queries (e.g., `Sprint data for teachables`)
- **Left panel:**
  - 📋 Executive Summary — narrative paragraph on velocity / completion rate.
  - 🚦 Sprint Health Index — `Velocity Score: X/10`, `Reliability: X%`, `Predictability: …`.
  - "Sprint Velocity Trend" inline ASCII-table.
  - 🔑 Key Findings & Recommended Actions for the team.
  - 🗓️ Velocity Forecast (often).
- **Right panel:**
  - "Team Information" card.
  - "Current Sprint Metrics" — big orange number for `15 points` (or whatever) with arrow indicating up/down.
  - "Velocity Trend — Last 6 Sprints" line chart.
  - "Table 1" with sprint-by-sprint data.

### Comparison queries (e.g., `Compare sprint data for cmdm and sfdc`)
- **Left panel:**
  - "Comparison of CMDM (SFDC) and WORK (SFDC) Sprint Data" header.
  - Comparison table with Velocity / Cycle Time / Throughput / Defect Rate / etc.
  - Key insights with supporting data.
  - Recommendations per team.
- **Right panel:** Side-by-side cards for each team plus the overlay velocity trend.

### Overall dashboard (`show me the overall sprint dashboard`)
- **Left panel:** Intentional placeholder — `📊 Your Sprint / Team Comparisons dashboard visualization is loading on the right panel. …` See [global rule G10](../Global_rules/00_global_rules.md#g10-dashboard-placeholder-is-the-response-not-a-stuck-load).
- **Right panel:** Multi-team grid: 4 teams shown as `BFOC | BookFairs UE | SFCDOM | Fatpipe` cards with Avg Velocity / Sprints / Trend %, plus an aggregate "Velocity Trend" line chart, "Work Distribution" stacked bar, and "Summary" tiles.

## What I check
| Check                                        | How                                                                |
|----------------------------------------------|--------------------------------------------------------------------|
| Velocity score consistency                   | Summary's velocity number ↔ right-panel Current Sprint Metrics big number. |
| Trend direction (up/down)                    | Match summary's "improving / degrading" claim to the line chart.    |
| For comparisons: which team is best          | Should be clearly named in the left-panel comparison table's Conclusion column. |
| Health index rating                          | Summary's `X/10` should match recent velocity vs target.            |
| Sprint count                                 | Summary cites "Last N sprints" — should match chart's x-axis labels. |

## Special — overall dashboard is intentionally short
Don't re-run `show me the overall sprint dashboard` thinking it's stuck. The left-panel placeholder text is the deliberate response; the right panel is where the data lives.

## Cross-env divergence patterns
- `Sprint data for teachables` → both envs typically have full responses; values may differ slightly across envs because each env has different sprint data backfills.
- `Compare sprint data for cmdm, nwri and core services` → frequently flags a Threat-keyword mismatch (PROD response includes the word `block` from a blocked story). Override to Match if both responses agree on the comparison conclusion.
- `show me the overall sprint dashboard` → both envs return identical placeholder text on the left; right-panel team grid may show slightly different numbers per env. Treat as Intent Match if right-panel structure is the same.
