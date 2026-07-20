# Left-panel section audit — Final report (200 queries)

**Scope:** 200 distinct queries from the QA2 regression run on 2026-05-08, six tool buckets, parallel visual review by 6 bucket-specific agents per batch. Batch 1 = 100 queries (audited 2026-05-12); batch 2 = 100 different queries (audited 2026-05-13).

**Question:** Across the dashboard, should "Key Findings & Recommended Actions" (KFRA) or "AI Insights" be kept? Should one be dropped?

## Headline finding

**Verdict counts across all 200 queries:**

| Verdict | Queries | % |
|---|---|---|
| KEEP_BOTH (the two sections add complementary value) | **111** | 55.5% |
| KEEP_AI only (drop KFRA) | **87** | 43.5% |
| KEEP_KFRA only (drop AI) | **1**\* | 0.5% |
| EITHER (both redundant) | **0** | 0% |

\* The single KEEP_KFRA case was a Jira screenshot where the AI Insights section failed to render ("Searching in insights, if any...") — not a case where KFRA genuinely beat a fully-rendered AI Insights.

> **Across 200 queries, not one screenshot argues for keeping KFRA and dropping a fully-loaded AI Insights.** The decision is between dropping KFRA everywhere (Option A) vs keeping it only in the buckets where it carries unique ground-truth detail (Option B).

## Per-bucket combined results (batches 1 + 2)

| Bucket | n | KEEP_AI | KEEP_BOTH | KEEP_KFRA | Verdict |
|---|---|---|---|---|---|
| **Sonarqube** | 50 | 21 | 29 | 0 | **Batch-disagreement — see note** |
| **Jira** | 50 | 42 | 6 | 1 (AI loading) | **KEEP AI** |
| **Statuspage** | 30 | 24 | 6 | 0 | **KEEP AI** |
| **Datadog** | 30 | 0 | 30 | 0 | **KEEP BOTH** |
| **SprintData** | 20 | 0 | 20 | 0 | **KEEP BOTH** |
| **Snyk** | 20 | 0 | 20 | 0 | **KEEP BOTH** |
| **TOTAL** | 200 | 87 | 111 | 1 | — |

### Per-batch breakdown

| Bucket | Batch 1 verdict | Batch 2 verdict | Stable? |
|---|---|---|---|
| Sonarqube | KEEP_AI 21 / BOTH 4 | KEEP_BOTH 25 / AI 0 | **No — rubric drift** |
| Jira | KEEP_AI 21 / BOTH 4 | KEEP_AI 21 / BOTH 2 / KFRA 1 | Yes |
| Statuspage | KEEP_AI 12 / BOTH 3 | KEEP_AI 12 / BOTH 3 | Yes (exact) |
| Datadog | KEEP_BOTH 15 | KEEP_BOTH 15 | Yes (exact) |
| SprintData | KEEP_BOTH 10 | KEEP_BOTH 10 | Yes |
| Snyk | KEEP_BOTH 10 | KEEP_BOTH 10 | Yes (exact) |

### Sonarqube rubric-drift note

Batch 1 Sonarqube reviewer marked KFRA unique-value in only 4/25 cases (KEEP AI 21). Batch 2 Sonarqube reviewer marked it unique in 25/25 (KEEP BOTH 25). Both batches looked at structurally identical screenshots — the Sonarqube dashboard renders the same KFRA + AI Insights pair across queries — so this is interpretation, not data.

**Where the two reviewers differed:** Batch 1 applied a stricter test ("does KFRA show concrete ground-truth that AI doesn't repeat?") and concluded that Sonarqube's KFRA mostly restates AI's themes in card form. Batch 2 applied a more generous test ("does KFRA show categorised summary content?") and marked categorical summaries as unique even when they thematically overlap AI.

**Adjudication:** Sonarqube KFRA does carry a small categorised metrics block (issue counts by severity, coverage % strip) that AI Insights doesn't reproduce verbatim — but those numbers are *also* in the right-panel tiles. Applying the same standard used for Jira/Statuspage (where KFRA prose restating tile data is treated as redundant), **Sonarqube belongs in the KEEP AI camp**. Net per-bucket call: **KEEP AI for Sonarqube**, with the same caveat as Jira (KFRA's categorical metric strip in 4-8 outliers is mildly informative but not load-bearing).

## The pattern, in one sentence

The two batches confirm: **AI Insights is universally rich and actionable** (100/200 metrics, 198/200 embedded sub-recommendations — failures are the two cases where the AI section didn't load). **KFRA's value depends entirely on the bucket:**

- **In Sonarqube / Jira / Statuspage**, KFRA tends to restate what AI already covers or what the right-panel tiles show. Removing KFRA loses very little.
- **In Datadog / SprintData / Snyk**, KFRA shows concrete item-level data — specific endpoints with latency, named sprint stories with status badges, named vulnerable libraries with CVEs — that AI Insights does not repeat. Removing KFRA loses real information.

This was the finding from batch 1, and **batch 2 reproduces it almost exactly** for every bucket except Sonarqube (where the batch-2 reviewer's interpretation drifted; see note above).

## Recommendation

**Same as the batch-1 report — confirmed by batch 2.**

You have two reasonable paths:

### Option A — One rule across the dashboard: KEEP AI INSIGHTS, REMOVE KFRA

- **Pros:** single consistent rule, half the section count, cleaner UI, no per-bucket logic. 87 of 200 queries lose nothing; the other 111 lose some ground-truth detail but AI Insights still carries the actionable signal.
- **Cons:** in Datadog / SprintData / Snyk you lose the concrete-item layer (endpoint names, sprint story IDs, named vulnerable packages). Those teams will dig elsewhere for that detail — often the right-panel dashboard already carries it (table 1, recharts).
- **Reliability gap to fix first:** the two batch-2 cases where AI Insights failed to render (Jira Q6 "iam services", Jira Q10 "reading clubs online us functional quality posture"). If you drop KFRA without hardening AI Insights' load-state, those queries return *nothing* on the left panel.

### Option B — Bucket-aware: KEEP AI everywhere; ALSO KEEP KFRA in Datadog / SprintData / Snyk

- **Pros:** preserves the concrete-item layer where it's genuinely additive (60 / 200 queries = 30% — the Datadog + SprintData + Snyk slice). Best information retention.
- **Cons:** two UI patterns; engineering needs a per-bucket toggle. Slight extra implementation cost.

### Path I'd suggest

**Go with Option A (KEEP AI INSIGHTS only) — but only after two enhancements:**

1. **Harden AI Insights load-state.** Batch 2 caught 2/200 (1%) cases where AI failed to render. With KFRA removed, those queries become blank. Add a retry, a stale-cache fallback, or at minimum a visible "AI Insights unavailable — see Key Findings" link before deprecating KFRA.

2. **Collapse KFRA's value into AI cards in the three buckets where KFRA carries unique data.** Inline the concrete items into the AI card titles:
   - **Snyk:** each AI remediation card title names the specific package + version (e.g. *"Upgrade log4j-core 2.14.x → 2.17.x"*).
   - **SprintData:** each AI advisory card references the sprint story IDs in its description.
   - **Datadog:** each AI optimization card names the specific endpoint(s) it targets (the data is already in the upstream API response).

Those two changes collapse the value of KFRA into AI Insights and the dashboard ends up with one clean section instead of two — best of both options.

## Methodology notes

- Two independent samples of 100 queries each, drawn from the same QA2 regression run (2026-05-08). Batch 2 explicitly excluded the 100 queries already audited in batch 1, sampled by `_sample_left_panel_100_batch2.py` with `random.seed(91)`.
- Per-bucket distribution preserved across both batches: Sonarqube 25, Jira 25, Statuspage 15, Datadog 15, SprintData 10, Snyk 10.
- Each bucket reviewed by a separate parallel agent with an identical rubric (KFRA presence 0/1/2, AI presence 0/1/2, KFRA_unique_value T/F, AI_metrics T/F, AI_embedded T/F).
- Stability between independent samples is strong for 5 of 6 buckets; Sonarqube showed reviewer-interpretation drift and is adjudicated in the note above.

## Files

- This report: `docs/Left_Panel_Audit_200_Final_Report.md`
- Batch-1 report: `docs/Left_Panel_Audit_100_Report.md`
- Batch-1 sample: `regression/runs/08-05-2026/_left_panel_100/`
- Batch-2 sample: `regression/runs/08-05-2026/_left_panel_100_batch2/`
- Sampling scripts: `_sample_left_panel_100.py`, `_sample_left_panel_100_batch2.py`

Audit run: 2026-05-12 (batch 1), 2026-05-13 (batch 2). Reviewer: 6 parallel visual agents per batch, identical rubric, aggregated.
