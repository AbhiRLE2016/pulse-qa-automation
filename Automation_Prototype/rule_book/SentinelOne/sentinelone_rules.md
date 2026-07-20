# SentinelOne (Endpoint Security) — Verification Rules

## Bucket detection
Queries map to **SentinelOne** if they contain `sentinelone` or `sentinel one` (case-insensitive). The smoke set has only one query: `SentinelOne dashboard`.

## Slow bucket — extra wait
Endpoint security charts take time to render — extra **8s cushion** after the AI summary completes.

## What the response looks like

### `SentinelOne dashboard`
- **Left panel:** Intentional placeholder:
  > 📊 Your SentinelOne (Endpoint Security) dashboard visualization is loading on the right panel. It contains detailed metrics, charts, and data tables for your request. Please refer to the dashboard cards on the right for comprehensive insights.

  Same pattern as Umbrella — this is the deliberate response, not a stuck load.

- **Right panel:**
  - "SentinelOne Endpoint Security Dashboard" header.
  - Overall coverage % (large green/red number) plus a smaller secondary % (often workstation vs server breakdown).
  - "Endpoint Footprint" — `X endpoints` figure.
  - "Compliance Summary" — multi-pill: Compliant / Ver. Outdated / Not Installed / Inactive / Decomm / No CMDB Match (mirrors Umbrella's structure).
  - "Coverage & Compliance Trend" stacked-bar chart.
  - "Non-Compliant Workstations" filterable table with the same chip set.

## OS dropdown filtering — UI only
Same pattern as Umbrella ([G13](../Global_rules/00_global_rules.md#g13-per-os-filters-via-ui-dropdown-not-text-query)):
1. Submit `SentinelOne dashboard` once.
2. Click the OS dropdown — `select[class*="ScopeSelect"]`.
3. Iterate `all` → `windows` → `macos` → `linux`.
4. Capture screenshots after each filter.

The standalone `sentinelone/sentinel_only.py` and the combined `umbrella_sentinel/umbrella_sentinel_audit.py` handle the 4-filter sweep automatically.

## What I check
| Check                                              | How                                                                  |
|----------------------------------------------------|----------------------------------------------------------------------|
| Coverage % matches endpoint count                  | The big % header should equal Compliant / Total endpoints.          |
| Compliance chip totals sum to "All" chip          | Same as Umbrella — internally consistent counts.                    |
| Per-OS dropdown filters propagate to all panels   | When OS = linux, both the % header and the chips should reflect Linux-only. |

## Cross-env divergence patterns
- `SentinelOne dashboard` → endpoint counts often differ across envs (e.g., QA2 = 6,657 endpoints vs PROD = 1,450). This is a **legitimate data divergence** because each env has different device populations. Do **not** override to Match.
- Both envs return the same left-panel placeholder text, so the diff is entirely right-panel data.

## DB cross-check (optional)
- `v_s1_compliance_latest` — materialized view, has `cmdb_os_type` and `compliance_status`.
- `sentinelone_agents` — raw agent list with `os_type`, `last_active_date`, `machine_type`, `raw_payload` (JSONB).
- `sentinelone_compliance_summary`, `sentinelone_cmdb_compliance`.

Always `MAX(sync_run_id)`. OS values: `windows`, `macos`, `linux`, `unknown`, NULL.
