# Umbrella (Cisco DNS Security) — Verification Rules

## Bucket detection
Queries map to **Umbrella** if they contain `umbrella` (case-insensitive). The smoke set has only one Umbrella query: `Umbrella dashboard`.

## Slow bucket — extra wait
Umbrella charts take time to render — extra **8s cushion** after the AI summary completes.

## What the response looks like

### `Umbrella dashboard` (the only smoke query for this tool)
- **Left panel:** Intentional placeholder:
  > 📊 Your Umbrella (DNS Security) dashboard visualization is loading on the right panel. It contains detailed metrics, charts, and data tables for your request. Please refer to the dashboard cards on the right for comprehensive insights.

  This is the deliberate response, not a stuck load. See [global rule G10](../Global_rules/00_global_rules.md#g10-dashboard-placeholder-is-the-response-not-a-stuck-load).

- **Right panel:**
  - "Umbrella Workstation Coverage" header with overall coverage % (and per-OS breakdown when filter is set).
  - "Endpoint Footprint" — `X endpoints` figure with delta vs previous.
  - "Compliance Summary" — multi-pill breakdown: Compliant / Ver. Outdated / Not Installed / Inactive / Decomm / No CMDB Match.
  - "Coverage & Compliance Trend" stacked-bar chart over time.
  - "Non-Compliant Workstations" filterable table at the bottom with chips: All / Ver. Outdated / Not Installed / Inactive / Decomm / No CMDB Match.

## OS dropdown filtering — UI only, not text query
Per [global rule G13](../Global_rules/00_global_rules.md#g13-per-os-filters-via-ui-dropdown-not-text-query), do **not** issue separate queries like `Umbrella dashboard for Windows`. Instead:

1. Submit `Umbrella dashboard` once.
2. Click the **OS dropdown** at the top-right of the visualization panel — it's a native `<select>` with class containing `ScopeSelect`.
3. Selector: `page.locator('select[class*="ScopeSelect"]').first.select_option(value='windows')`.
4. Values: `all`, `windows`, `macos`, `linux`.
5. Capture screenshots after each filter switch.

The standalone `umbrella_sentinel/umbrella_sentinel_audit.py` does this 4-filter sweep and writes per-filter screenshots under `umbrella/runs/{date}/{filter}/`.

## What I check
| Check                                              | How                                                                  |
|----------------------------------------------------|----------------------------------------------------------------------|
| Compliance Summary card sums match chip totals     | Sum of (Compliant + Ver. Outdated + Not Installed + Inactive + Decomm + No CMDB Match) on the summary card should equal the "All" chip total at the bottom. |
| Per-OS filter chips reflect dropdown selection    | When OS = windows, the chips should only count Windows endpoints.    |
| Coverage % matches Endpoint Footprint and Compliance Summary | All three reads (header %, endpoints number, compliance breakdown) should be internally consistent. |

## Cross-env divergence patterns
- `Umbrella dashboard` → **frequent genuine divergence**: PROD often shows 0 endpoints if the upstream sync hasn't run, while QA2 has thousands. This is a pipeline issue worth raising — do **not** override to Match.
- Both envs return the **same left-panel placeholder text**, so the cross-env diff is entirely on the right-panel data. Verify visually.

## DB cross-check (optional)
For deeper verification, query the source tables in AWS RDS PostgreSQL:
- `umbrella_compliance_summary` — aggregate per `sync_run_id` (no OS breakdown).
- `umbrella_cmdb_compliance` — per-device, has `cmdb_os_type` column.
- `umbrella_roaming_computers` — device records with `os_type`, `last_sync`.
- `umbrella_agent_versions`, `umbrella_networks`, `umbrella_destination_lists`.

Always use the latest `sync_run_id` (`MAX(sync_run_id)`), never hardcoded.
