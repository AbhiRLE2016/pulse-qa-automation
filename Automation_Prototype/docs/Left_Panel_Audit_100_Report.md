# Left-panel section audit — "Key Findings & Recommended Actions" vs "AI Insights"

**Scope:** 100 queries from the QA2 regression run on 2026-05-08, six tool buckets, parallel visual review by six bucket-specific agents.
**Question:** Across the dashboard, which of the two recommendation sections should be kept and which removed?

## Headline finding

**Verdict counts across the 100 queries:**

| Verdict | Queries | % |
|---|---|---|
| KEEP_AI only (drop KFRA) | **54** | 54% |
| KEEP_BOTH (the two sections add complementary value) | **46** | 46% |
| KEEP_KFRA only (drop AI) | **0** | 0% |
| EITHER (both redundant) | **0** | 0% |

> **Not one of the 100 queries argues for keeping KFRA and dropping AI Insights.** The only real question is *whether KFRA carries enough unique ground-truth content to keep alongside AI*.

## Result by bucket

| Bucket | n | Recommendation | KFRA carries unique value | AI has Current/Target metrics | AI has embedded sub-recommendations |
|---|---|---|---|---|---|
| **Sonarqube** | 25 | KEEP AI (21) / BOTH (4) | 4 / 25 (16%) | 0 / 25 (0%) | 25 / 25 (100%) |
| **Jira** | 25 | KEEP AI (21) / BOTH (4) | 4 / 25 (16%) | 25 / 25 (100%) | 25 / 25 (100%) |
| **Statuspage** | 15 | KEEP AI (12) / BOTH (3) | 3 / 15 (20%) | 15 / 15 (100%) | 15 / 15 (100%) |
| **Datadog** | 15 | KEEP BOTH (15) | 15 / 15 (100%) | 15 / 15 (100%) | 15 / 15 (100%) |
| **SprintData** | 10 | KEEP BOTH (10) | 8 / 10 (80%) | 0 / 10 (0%) | 10 / 10 (100%) |
| **Snyk** | 10 | KEEP BOTH (10) | 10 / 10 (100%) | 0 / 10 (0%) | 10 / 10 (100%) |
| **TOTAL** | 100 | — | 44 / 100 | 55 / 100 | 100 / 100 |

## The pattern, in one sentence

Across **every** bucket, AI Insights is always rich and almost always has embedded sub-recommendations (100/100). The deciding factor is **what KFRA shows**:

- **In Sonarqube / Jira / Statuspage** KFRA tends to *restate* what AI Insights already covers (the same finding, just in card form without the embedded action or metrics). Removing KFRA loses almost nothing.
- **In Datadog / SprintData / Snyk** KFRA shows **concrete item-level data** that AI Insights does *not* repeat — specific endpoints with their latencies, named sprint stories with status badges, specific vulnerable libraries with CVEs. Removing KFRA loses real information.

## Cell-by-cell evidence

### Sonarqube (25 queries) → KEEP AI

Across all 25 queries, AI Insights is dense with embedded sub-recommendations and the same findings KFRA shows, restated as actions. KFRA is only uniquely useful in 4 / 25 — and the uniqueness is just a small quality-metrics table that the right-panel tiles already cover.

Representative cases:
- `Code coverage for pmdm` — KFRA and AI both cover the coverage gap. AI adds the embedded "increase coverage" sub-recommendation. Removing KFRA loses nothing.
- `maintainability for kong` — KFRA is a thin top strip with no detail. AI carries 4 cards with embedded actions.
- `maintainability for reading clubs online us` — KFRA is a narrow strip; AI is far denser.

### Jira (25 queries) → KEEP AI

Same picture, stronger. AI Insights carries every Jira card with metric chips + embedded actions; KFRA is empty/thin in 21 / 25 cases (the body of the section is sometimes just the header with no cards). Only 4 outliers — `ecms Functional quality posture / Defects`, `data lake engineering Production defects`, `bookfairs ca Open defects` — show KFRA-only insights (defect-aging actions). Even there, AI captures the same themes.

Representative cases:
- `Production defects for kafka`, `Production defects for nwri`, `Defects for otm services` — KFRA is essentially blank, only the header renders. AI carries the entire narrative.
- `Defects for ecms` — KFRA has 3 actions (one is a defect-aging callout); AI repeats the themes with chips. Worth a KEEP_BOTH but not strictly required.

### Statuspage (15 queries) → KEEP AI

KFRA in this bucket is almost always a paragraph that **restates the table** sitting directly above it (uptime %, incident count). AI Insights converts the same data into discrete cards: `Operational Health Summary`, `Implement Automated Runbooks`, `Continuous Monitoring` — each with MTTR/MTTA targets and `Engineer Runbooks` chips. KFRA is uniquely useful in only 3 / 15 cases (where it flags a specific outlier row).

Representative cases:
- `emergency change requests for kong / ecms / data engineering` — KFRA is descriptive prose, AI has discrete runbook actions with reduction targets.
- `Mttr for aem-corp` — One of the 3 unique-value cases — KFRA highlights a specific outlier MTTR; AI then adds the runbook actions. Both worth keeping here.

### Datadog (15 queries) → KEEP BOTH

This is where the equation flips. **Every Datadog screenshot has unique KFRA content (15 / 15)**. KFRA lists specific endpoint diagnoses — *which* endpoints are slow, *how* slow, *why* (e.g. "service:crmbf-cis-016 P95 1483ms exceeding 500ms backend threshold"). AI Insights cards then quantify the overall health (`Healthy: Score 92/100`), surface Current vs Target latency, and offer "Optimize Database Queries" actions.

The two are **non-overlapping**: KFRA = qualitative endpoint-level diagnosis, AI = quantitative scoring + remediation. Removing either loses real content.

Representative cases:
- `Latency times for sfdc` — KFRA flags `crmbf-cis-016` at 16,287ms (specific endpoint); AI gives the overall health score + DB-query optimisation action.
- `Page load times for message bridge` — KFRA names 3 slow endpoint families; AI shows latency-trend cards with Current/Target ms.

### SprintData (10 queries) → KEEP BOTH

KFRA lists **actual sprint backlog items / user stories** with status badges (concrete tickets). AI Insights provides **strategic advisory cards** with embedded actions. Different content types — keeping both gives the team both the "what work is in flight" view and the "how should we plan" view.

Representative cases:
- `Sprint data for myscholastic / bookfairs ca / amazon mq` — KFRA enumerates concrete stories; AI gives prioritised recommendations.

### Snyk (10 queries) → KEEP BOTH

**All 10 / 10 KFRA cards are uniquely valuable** — they list named vulnerable libraries (specific CVEs / packages). AI Insights then turns these into prioritised remediation actions with "Take Action" buttons. Without KFRA you lose the actual list of broken dependencies; without AI you lose the prescribed remediation order.

Representative cases:
- `vulnerability dependencies for payment portal / bookfairs us / kafka` — KFRA names specific libraries (e.g. `log4j-core 2.14.x`); AI translates to upgrade actions.

## Recommendation

You have two reasonable paths. Pick based on engineering effort vs UI consistency:

### Option A — One rule across the dashboard: **KEEP AI INSIGHTS, REMOVE KFRA**
- **Pros:** Single consistent rule, ~half the section count, cleaner UI, no per-bucket logic. 54% of queries lose nothing; the other 46% lose some ground-truth detail but AI Insights still carries the actionable signal.
- **Cons:** In Datadog / SprintData / Snyk, you lose the concrete-item layer (endpoint names, sprint story IDs, named vulnerable packages). Those teams will want to dig somewhere else to find that detail — often the right-panel dashboard does carry it (table 1, recharts), so the loss is not catastrophic.

### Option B — Bucket-aware: **KEEP AI everywhere; ALSO KEEP KFRA in Datadog / SprintData / Snyk**
- **Pros:** Preserves the concrete-item layer where it's genuinely additive (46% of queries). Best information retention.
- **Cons:** Two UI patterns; engineering needs a per-bucket toggle. Slight extra implementation cost.

### Path I'd suggest

**Go with Option A (KEEP AI INSIGHTS only) — but only after one small enhancement.**

In the three buckets where KFRA carries unique value (Datadog, SprintData, Snyk), have the **AI Insights cards reference the underlying items inline**. For example:
- Snyk: each AI Insights remediation card already says "upgrade dependency X to Y" — make sure the package name is right there in the card title.
- SprintData: each AI Insights card mentions the sprint story IDs in its description.
- Datadog: each AI Insights card names the specific endpoint(s) it's targeting (the data is already there in the upstream API response).

That collapses the value of KFRA into AI Insights — and the dashboard ends up with one clean section instead of two. **Best of both options.**

## Files

- This report: `docs/Left_Panel_Audit_100_Report.md`
- Per-bucket agent outputs (raw): each agent's transcript captured in the background-task output files
- Sample input: `regression/runs/08-05-2026/_left_panel_100/*.json` (100 query × screenshot index)

Audit run: 2026-05-12. Reviewer: 6 parallel visual agents, identical rubric, results aggregated.
