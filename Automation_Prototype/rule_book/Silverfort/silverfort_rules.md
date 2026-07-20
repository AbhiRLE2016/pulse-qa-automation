# Silverfort (Identity Security) — Verification Rules

## Bucket detection
Queries map to **Silverfort** if they contain `silverfort` (case-insensitive). The smoke set has one query: `Silverfort dashboard`.

## Slow bucket
Listed as a slow bucket — extra 8s cushion. In practice, however, most user accounts in this workspace **don't have access** to Silverfort data.

## What the response looks like — RBAC-restricted
For the credentials currently used in the smoke runner, the response is consistently:

> I'm sorry, but your current role does not have access to **Identity Security (Silverfort)** data. You have access to the following services:
> - Defect Tracking (Jira)
> - Operations (ServiceNow, Statuspage, Site24x7, Opsgenie)
> - Performance Monitoring (Datadog)
> - Code Quality (SonarQube)
> - Endpoint Security (SentinelOne)
> - …

This is **not an error or a stuck load** — it's the AI correctly enforcing RBAC. See [global rule G9](../Global_rules/00_global_rules.md#g9-not-configured-and-no-access-are-responses-not-failures).

## What the response *should* look like (with proper access)
- **Left panel:** Status pill with identity-security posture — flagged accounts, MFA-protected vs unprotected service accounts, lateral-movement risk.
- **Right panel:** Identity Security Dashboard with policy coverage, account inventory, recent flagged events.

## What I check
| Check                                              | How                                                                  |
|----------------------------------------------------|----------------------------------------------------------------------|
| RBAC denial response shape                         | Should explicitly list the services the user *does* have access to. |
| If granted access: status pill consistency         | (Not currently exercised in smoke runs.)                            |

## Cross-env divergence patterns
- `Silverfort dashboard` → with the current credentials, all envs return the **same RBAC denial**. This is an Intent Match.
- If credentials change to a Silverfort-enabled account, expect each env to have different policy/account counts, similar to the Umbrella/SentinelOne pattern.

## How to handle in reports
- Verdict: `All Not Configured` (3-way) or `Both Not Configured` (QA2 vs PROD) when all envs return the RBAC denial.
- The HTML report shows these with grey muted styling, not red — they're noise-cancelled, not errors.

## Future work
If/when the smoke runner is given a Silverfort-enabled account, this rule sheet should be expanded with the actual data shape, status thresholds, and known divergence patterns.
