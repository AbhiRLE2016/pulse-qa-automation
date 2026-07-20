# SonarQube — Verification Rules

## Bucket detection
Queries map to the **Sonarqube** bucket if they contain any of: `code quality`, `code coverage`, `maintainability`, `reliability`, `compare code` (case-insensitive). See `BUCKET_MAP` in `validator.py`.

## What the response looks like

### Single-app queries (e.g., `Code quality for bookfairs us`)
- **Left panel — AI Insights:** Status pill (🟢 Green / 🟡 Yellow / 🔴 Red), one-line conclusion, then "Code Quality Metrics Breakdown" with Bug count / Code Smells / Coverage / Ratings / Duplication.
- **Right panel — Visualization:**
  - "Application Information — <App Name>" card (functional reliability, business criticality, support classification).
  - "Code Quality Metrics" card with letter grade (A–E), Critical/High Vuln counts, Coverage %.
  - "Code Quality Trends — Last 8 Sprints" line chart with **5 tabs**: SonarQube, Bug, Coverage, Reliability, Maintainability.
  - Bottom row: 4 metric tiles — Code Coverage %, Code Reliability A-rating, Code Maintainability A-rating, Duplicated Lines %.

### Comparison queries (e.g., `Compare code quality for sfdc and cmdm`)
- **Left panel — AI Insights:** Header "Comparison of A and B Code Quality", a comparison table (Metric / A / B / Conclusion), then key insights with supporting data.
- **Right panel — Visualization:** "Application Overview" stacked card showing both apps side-by-side with Reliability / Security / Maintainability / Coverage / Duplications, plus the trends chart with both apps overlaid.

## What I check
| Check                                            | How                                                                  |
|--------------------------------------------------|----------------------------------------------------------------------|
| Status pill (🟢/🟡/🔴) matches metric severity    | Read summary first sentence; cross-check against right-side cards.   |
| Coverage % cited in summary matches the card     | Look at "Code Coverage" tile (bottom row) on right; compare to claim. |
| Bugs / Code Smells / Vulnerabilities counts      | Look at "Critical Vulnerabilities" / "High Vulnerabilities" / Code Quality Metrics card. |
| Letter grade (A–E) consistency                   | The right-panel "Code Quality Rating" letter should match the summary's overall verdict. |
| For comparisons: which app is "best"             | The left-panel comparison table's `Conclusion` column.                |

## Status thresholds (from contradiction matrix)
| Topic           | High threshold | Good threshold | Adequate threshold |
|-----------------|----------------|----------------|--------------------|
| coverage        | 80%            | 70%            | 60%                |
| quality         | 80%            | 70%            | 60%                |
| maintainability | 80%            | 70%            | 60%                |
| reliability     | 90%            | 80%            | 70%                |
| security        | 90%            | 80%            | 70%                |

If the AI says "high" but the cited percentage is below the High threshold → `Defect`. If the AI says "low" but a vulnerability count is non-zero → `Defect`.

## Common verification pitfalls
- **Comparison queries often have 0 chars in the right-panel metric extractor** — the comparison view doesn't expose individual metric cards in the way the validator scrapes. The right panel is rendered, but the extractor sees a table not labelled cells. Don't flag these as "metric cards empty"; verify visually.
- **Coverage % regex** can pick up the wrong number if the response cites multiple percentages (e.g., "46.8% coverage but 5% test coverage"). Always cross-check against the right-panel Code Coverage tile.
- **Letter grade vs status pill** — Sonar grades A/B are usually 🟢, C is 🟡, D/E are 🔴. If they disagree, the pill wins as the "intent".

## Known QA1/QA2/PROD divergences (historical)
- 3-way comparison queries (`Compare code quality for sfdc, cmdm and nwri`) frequently produce **different "best" conclusions** across envs because each env has different sync timestamps for SonarQube data. This is a real divergence, not a verifier bug.
- 2-way comparisons (`Compare code quality for sfdc and cmdm`) usually align in conclusion (which app is better) but cite different absolute numbers.

## Workflow extras
The standalone `sonarqube/sonarqube_audit.py` runs deeper per-app audits with results under `sonarqube/runs/{date}/{app_slug}/`. The smoke test only does a quick top-level check.
