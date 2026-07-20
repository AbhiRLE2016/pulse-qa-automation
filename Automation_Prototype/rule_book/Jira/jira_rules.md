# Jira — Verification Rules

## Bucket detection
Queries map to the **Jira** bucket if they contain any of: `functional quality`, `defects for`, `defects of`, `the defects` (case-insensitive). Sprint-data queries go to the SprintData bucket, not Jira.

## What the response looks like

### Single-app defect queries (e.g., `Open defects for amazon mq`, `Production defects for reading clubs online us`)
- **Left panel:**
  - 📋 Executive Summary — one-line status (🟢 GREEN / 🟡 YELLOW / 🔴 RED) with defect counts.
  - 💡 Quick Insight — actionable comment about defect-prevention or risk.
  - 📊 Defect Analysis — severity breakdown (Blocker / Critical / Major / High / Medium / Low / Unprioritized) vs threshold, target met/missed flags.
  - Production vs QA bug counts.
- **Right panel:**
  - "Application Information" card.
  - "Production Defects" card with Critical Severity / High Severity / Others counts and Defect Resolution Rate %.
  - "Functional Defects — Prod vs QA (Last 8 Sprints)" stacked-bar chart.
  - Often a `Table 1` row at the bottom for raw issue listing.

### Comparison queries (e.g., `Compare defects for sfdc and nwri`, `Compare functional quality posture for cmdm and core services`)
- **Left panel:** "Comparison of A vs B (or A only if B not found)" table — Metric / App1 / App2 / Conclusion. Includes Blocker / Critical / Major / High / Medium / Low rows, plus Total Bugs / Prod Bugs / QA Bugs / UAT Bugs / Avg Age / Oldest Bug / Created Last 7d.
- **Right panel:** Two side-by-side cards for each app being compared, each showing reliability/criticality + the Production Defects donut + the Functional Defects stacked-bar.

## What I check
| Check                                          | How                                                                |
|------------------------------------------------|--------------------------------------------------------------------|
| Status pill matches Critical/Blocker count    | If Critical > 0 → must be RED; if all severities = 0 → must be GREEN. |
| Total open defects in summary matches card    | Right card `TOTAL OPEN DEFECTS` value vs summary total.             |
| Critical defect age vs SLA                    | Summary often cites "X days old" — verify against `Avg Age` row.    |
| For comparisons: which app is worse           | The summary should clearly identify the worse-performing project.   |
| Status assessment ↔ severity gap             | Summary's `gap: +N` claim should match `current count - threshold`. |

## Special — comparison-query right panel often empty
For comparison queries, the right-side "Application Information" cards render but the validator's metric-extractor frequently captures < 50 chars. **This is normal**, not a failure — the comparison view's right panel is mostly the side-by-side cards, not labelled metric cards. Verify visually.

## Special — "Data for X was not found"
When a comparison query cites two apps but only one exists in the data, the response says:
> Data for 'cmdm' was not found in the results. The available data is for 'CORE SERVICES (CORE)'.

This is **not a Defect or Error** — it's the AI being honest about partial data. Both QA1 / QA2 / PROD should produce the same partial response for the same missing app. If they do, that's an Intent Match.

## Status color mapping
| Color    | Trigger                                                              |
|----------|----------------------------------------------------------------------|
| 🟢 GREEN | Critical = 0, Blocker = 0, total < target, no overdue items.        |
| 🟡 YELLOW | Some High/Medium issues but no Critical/Blocker, or aging items.    |
| 🔴 RED   | Any Critical or Blocker > 0, or many overdue items.                  |

## Sprint-data queries are different — see [SprintData/](../SprintData/sprint_data_rules.md)
Don't confuse "Sprint data for teachables" with "Defects for teachables". They go to different buckets and use different right-panel layouts (Velocity Trend chart, Work Distribution stacked bar, Sprint Comparison cards) instead of the Production Defects donut.

## Cross-env divergence patterns
- `Open defects for X` → both envs typically GREEN with zero defects. If audit-status diverges (Pass vs Warning) but both summaries say GREEN/zero, that's a **false positive** — override to Match.
- `Compare defects for sfdc and nwri` → both envs often produce identical full-comparison tables. The right-panel metric-card extractor will return short text; that's fine.
- `Compare functional quality posture for cmdm and core services` → if both envs say "Data for cmdm was not found", they're aligned.
