# Statuspage / OpsGenie / Site24x7 — Verification Rules

> The Statuspage bucket actually covers **four** tools: Statuspage (uptime), OpsGenie (incidents), Site24x7 (synthetic monitoring), and ServiceNow CHG (change requests). The Pulse AI synthesizes them into one response per query.

## Bucket detection
Queries map to **Statuspage** if they contain any of: `uptime`, `incidents`, `mtta`, `mttr`, `change requests` (case-insensitive).

## Query patterns
| Query keyword              | Backing tool          | Example                                |
|----------------------------|-----------------------|----------------------------------------|
| `uptime percentage`        | Statuspage            | `Uptime percentage for classroom magazines` |
| `incidents for`            | OpsGenie / Statuspage | `Incidents for state program`          |
| `mtta for`                 | OpsGenie              | `Mtta for fusion`                      |
| `mttr for`                 | OpsGenie              | `Mttr for wmi`                         |
| `emergency change requests` | ServiceNow CHG       | `emergency change requests for kong`    |

## What the response looks like

### Single-app uptime / Mtta / Mttr queries
- **Left panel:**
  - Status pill (🟢 / 🟡 / 🟢 with `Status: ⚙️ Not Configured` for unmonitored apps).
  - "What happened" — short paragraph.
  - "What does it mean for the project" — one-liner.
- **Right panel:**
  - "Application Information" card.
  - "Operational Metrics" with the headline `100%` uptime gauge (or whatever number).
  - "Uptime & Incident Count Trend — Last 8 Weeks" line chart (often empty for unmonitored apps).
  - Bottom row: 4 metric tiles — Production Incidents (count), Uptime %, MTTR / MTTA (in mins), Backup Status.

### Incidents queries (e.g., `Incidents for core services`)
- **Left panel:**
  - 📋 Executive Summary with status.
  - 🚨 Incident Breakdown table — Severity / Count / Avg Response Time / Status — listing P1 through P5 with green/yellow/red flags.
  - 🔑 Key Findings & Recommended Actions.

### Emergency change requests (e.g., `emergency change requests for kong`)
- **Left panel:**
  - Status (🟢 / 🟡 — Yellow if any emergency change exists at all).
  - "Emergency Change Request Breakdown" table.
  - Notes "Unanswered Emergency Change for kong" if there's an open one.

## What I check
| Check                                          | How                                                                       |
|------------------------------------------------|---------------------------------------------------------------------------|
| Uptime % in summary vs right card             | Right-panel "Uptime" tile should match summary value.                    |
| MTTA / MTTR claimed vs right tile             | Look at "MTTR / MTTA" tile in mins; compare to summary.                   |
| Status pill matches incident severity         | If P1 > 0 → must be RED or YELLOW; if all zero → GREEN.                  |
| For emergency-CHG: number of open CHGs        | Even one open emergency change should bump status from GREEN to YELLOW.   |

## Special — "Not Configured" responses
Many apps don't have a Statuspage/OpsGenie subscription. Their responses look like:
> Status: ⚙️ Not Configured
> What happened: This project does not have scholastic.statuspage.io or pingdom integration configured.

This is **not an Error** — it's the AI correctly reporting absence of monitoring. Both QA2 and PROD will produce the same "Not Configured" answer for the same app.

## Cross-env divergence patterns
- `Uptime percentage for classroom magazines` → both envs report 100% uptime / Not Configured.
- `Incidents for state program` → both envs typically GREEN; if audit-status flips (Pass vs Warning) but both responses report zero incidents, override to Match.
- `Mtta for fusion`, `Mttr for wmi` → both Not Configured for these apps.
- `emergency change requests for kong` → **genuine intent-differs candidate**: PROD recently logged 1 emergency change (CHG0090162, closed Incomplete) that QA2 didn't have. Real data difference, do **not** override.
