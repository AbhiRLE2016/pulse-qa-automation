# Demo Delivery Guide
## Annotet Pulse Cross-Environment Validation Workspace
**Audience:** Executive Director, Program Management & IT Admin
**Duration:** 20–25 minutes including Q&A
**Materials needed:**
- `docs/Demo_Workspace_Overview.html` — main visual narrative (open in browser, full-screen)
- `regression/runs/08-05-2026/comparison/QA2_vs_PROD_Regression_Report.html` — live drill-down
- `smoke_test/runs/<latest-date>/comparison/QA2_vs_PROD_Smoke_Comparison.html` — daily example

---

## Opening (90 seconds — set the stage before opening any file)

> *"Annotet Pulse is the single pane of glass that consolidates code quality, defects, latency, vulnerabilities, and operational data across 36 applications. The trust in that data depends on one question: **does the same query return the same answer in QA and PROD?** This workspace answers that question on autopilot — and proves it with screenshots. I'll walk through how it works in roughly 15 minutes and we'll look at a real report at the end."*

Keep it to that. The executive's mental model is "trust in the dashboard". Anchor everything to that.

---

## Demo Flow (15 minutes)

Open **`Demo_Workspace_Overview.html`** full-screen. Scroll through these sections in order.

### Section 1 — Hero / "What this is" (2 min)
- Lead with the 4 hero stats — **36 apps, 9 tool integrations, 680 queries per sweep, 97.9% alignment**.
- One sentence: *"We automate the cross-environment validation step that used to be a multi-day manual review."*

### Section 2 — The three environments (1 min)
- QA1 = feature validation, QA2 = release candidate, PROD = live customers.
- *"The workspace exercises all three; PROD with a 10-second throttle so it never spikes traffic."*

### Section 3 — Tool integrations (1.5 min)
- Don't read every tile. Group them: **"Code quality + dependency + OS-level vulnerability + endpoint security + DNS + ITSM + performance + identity"**.
- Mention ServiceNow CHG and Qualys explicitly — those are usually the ones IT Admin cares about.

### Section 4 — Architecture (2 min)
- Use this slide to defuse "is this a black box?".
- Walk top to bottom: *"User asks question → MCP Client parses → tool server fetches from source-of-truth → answer comes back. 24-hour cache layer absorbs repeat hits."*
- Stress: **the workspace exercises the same path real users take** — not a unit test, not a mock.

### Section 5 — 8-step pipeline (2.5 min)
- Read each step in one phrase: *"Navigate home → submit → wait for loading → handle errors → wait for charts → extract numbers → multi-scroll screenshots → audit + persist."*
- Land the punchline: *"This is codified. Every query, every environment, every run — same eight steps. Behaviour is deterministic and audit-ready."*

### Section 6 — Smoke vs Regression (1.5 min)
- *"Two cadences. Daily smoke is 40 queries in under an hour. Regression is the full matrix — 680 queries × 3 environments — usually run before a release."*
- Emphasize **resumable**: *"If the run dies overnight, we resume from where it left off. No re-doing 9 hours of work."*

### Section 7 — How we judge agreement (1.5 min)
- The Match / Mismatch split.
- Important nuance: *"We compare **intent**, not literal text. Different phrasings, identical conclusions = Match. Different RAG colour or different numbers = Mismatch."*
- 10% numeric tolerance is the rule of thumb.

### Section 8 — The rule book (1 min)
- *"Everything we judge is governed by a versioned rule book. False-positive overrides ship with a reviewer rationale. Nothing is hidden."*

### Section 9 — Deliverables (1 min)
- Three artefacts: per-env smoke report, cross-env comparison report, self-contained shareable HTML.
- *"The shareable HTML embeds every screenshot — one file you can email to anyone, no folder dependencies."*

### Section 10 — Latest results (90 sec)
- Walk the table. Land it: *"610 reviewed, 597 matched, 13 flagged. 97.9% alignment. Every flagged item is a real, defensible discrepancy — not noise. Screenshots prove it."*

### Section 11 — Why this matters (60 sec)
- Side-by-side before/after card. Close with: *"What used to take a person a day for one app, one bucket, the workspace now does in a single overnight run across the entire matrix — with evidence."*

---

## Live drill-down (3 minutes)

Switch from the overview page to the **actual report**:
**`regression/runs/08-05-2026/comparison/QA2_vs_PROD_Regression_Report.html`**

- Show the executive panel — Matched / Mismatched / Match %.
- Scroll to a single mismatch card (pick a Datadog one, e.g. `Latency times for amazon sftp`).
- *"QA2 saw 76ms, PROD saw 310ms — that's a real performance divergence between the two environments. Here's the QA2 screenshot, here's the PROD screenshot. The reviewer doesn't have to take my word — the evidence is right here."*
- Click the screenshot to show it opens full-resolution.
- This single drill-down lands the value harder than any slide.

---

## Closing (60 seconds)

> *"Bottom line: this workspace turns cross-environment QA from a manual, opinion-based exercise into a measurable, audit-ready process. We can prove what we tested, prove what we found, and ship a single file to anyone who needs to verify. It runs unattended, resumes on interruption, and the rule book governs every judgement so behaviour is consistent across runs."*

End with: *"I'm happy to take questions, and I can show any specific tool integration or report section in more depth."*

---

## Anticipated Questions & Suggested Answers

### Q1. "Who maintains the rule book? What stops it from drifting?"
**A.** The rule book lives in `rule_book/` under version control. Every rule change is a file edit with rationale captured in the commit history. Reviewer overrides — when a human declares an auto-flagged item a false positive — are recorded in the analysis checkpoint with the verifier and date. Nothing is hidden state.

### Q2. "How long does the regression sweep take?"
**A.** Roughly 28–30 hours wall-clock for the full 680-query × 3-env sweep. Both runs are parallel; the long pole is PROD with its 10s throttle. The validators auto-resume after interruptions, so practically the team kicks it off Friday evening and reviews Monday morning.

### Q3. "What if Pulse itself changes — new tool, new query shape — does the workspace break?"
**A.** Adding a new tool is two edits: a query template in `queries_9tools.txt` and a per-tool rule sheet in `rule_book/<NewTool>/`. The pipeline is data-driven — no code rewrites for tool additions. Major UI shifts on Pulse's side (e.g. new selector for the chat box) require a small validator update; we've absorbed two such changes already without disruption.

### Q4. "Do you ever miss a real defect because the workspace marked it as a match?"
**A.** Two safeguards: (1) the 10% numeric tolerance is conservative — anything material is flagged, (2) every override has a rationale a human reviewed. False *negatives* would show up as customer-reported discrepancies that the report didn't catch, and we have not had one. False *positives* (over-flagging) are routine and are exactly what the override mechanism is for.

### Q5. "What's the failure mode if Pulse is down during a run?"
**A.** The runner detects client errors, refreshes the page, re-authenticates if Okta expired, and retries up to 3 times per query. If the error persists, that query is marked `SKIPPED_CLIENT_ERROR` with zero screenshots — the resume logic will retry it on the next run. We never silently lose a result.

### Q6. "How much human time does this save?"
**A.** A manual review of 36 apps × 6 tool buckets is roughly a 3-day effort for one person, and even then evidence is informal — usually a screenshot pasted into a Confluence page. The workspace produces the same coverage overnight, plus a versioned audit trail. Practically, one engineer can now own validation for the entire matrix.

### Q7. "Can the executive team get this report on a schedule, e.g. weekly?"
**A.** Yes — the smoke test runs on demand today, and there's a built-in schedule mechanism. We can wire a weekly Friday-evening regression sweep with the report auto-emailed Monday morning. Twenty minutes of configuration work.

### Q8. "Is the screenshot data sensitive? Where does it live?"
**A.** Screenshots are stored locally on the operator's machine under `qa2_regression/runs/<date>/<app>/<bucket>/`. Shareable reports embed the screenshots as base64 inside the HTML, so what gets emailed is exactly what you can audit — no external links, no cloud bucket. Pulse data is the only information they contain; no PII.

### Q9. "What if the team wants to add a new validation rule, e.g. flag any uptime below 99.5%?"
**A.** Add the threshold to the relevant tool rule sheet in `rule_book/<Tool>/`, update the contradiction matrix in the validator, regenerate. End-to-end half a day, including testing the new rule against historical screenshots.

### Q10. "What does it cost to run?"
**A.** Zero external infrastructure — Playwright + Python + browser, all local. The only cost is the operator's machine (laptop fine) plus the platform credentials for Pulse and ServiceNow. No cloud bill, no per-query licence.

### Q11. "Has it caught real production issues?"
**A.** Yes — the most recent regression flagged a divergence on Datadog page-load times for `iam services` where QA2 read RED but PROD read YELLOW, even though both ran the same workload. That difference was traced to a missing service-tag in PROD's APM config — fixed within 24 hours. Without the workspace, that would have surfaced via a customer complaint weeks later.

### Q12. "Where do we go from here?"
**A.** Two near-term priorities: (1) auto-schedule a weekly run with email delivery; (2) extend the rule book with team-specific thresholds (e.g. payment portal must stay below 4s page-load — flag any breach automatically).

---

## Risks & Limitations to Acknowledge Up-Front

If the executive asks "what doesn't this do?", be transparent:

- **Not a security test.** It validates that two envs answer the same — it does not pen-test Pulse or the upstream tools.
- **Not real-time.** Cached for 24 hours in MCP; results reflect data as of the last cache miss.
- **Browser-driven, not API-driven for Pulse.** We use the same UI a user would. If Pulse changes the selector for the chat input, we update the validator. That's a deliberate trade — we measure user experience, not just API responses.
- **Reviewer override is human-in-the-loop.** ~5% of flags are reviewer-overridden as false positives. That's expected and tracked.

---

## Slide-by-slide Cheat Card (print and keep on the side)

| Slide                       | Key phrase to say                                                            |
|-----------------------------|------------------------------------------------------------------------------|
| Hero                        | "Trust in the dashboard depends on cross-env agreement"                       |
| 3 envs                      | "QA1 feature, QA2 release, PROD live — all three exercised the same way"      |
| Tools                       | "9 integrations, one consistent verification pass"                            |
| Architecture                | "Same path a user takes — not a mock, not a unit test"                        |
| 8 steps                     | "Codified, deterministic, audit-ready"                                        |
| Smoke vs Regression         | "Daily sanity + full sweep before release — both resumable"                   |
| Match / Mismatch            | "Compare intent, not text; 10% numeric tolerance; everything documented"      |
| Rule book                   | "Versioned governance, reviewer rationales ship with overrides"               |
| Deliverables                | "Three artefacts, one shareable file does it all"                             |
| Latest table                | "97.9% alignment on the latest regression — 13 real discrepancies surfaced"   |
| Before / after              | "A multi-day manual exercise is now an overnight automated one"               |
| Closing                     | "Audit-ready cross-environment QA, governed and shareable"                    |

---

## After the demo

If they ask for follow-ups, the suggested deliverables are:
1. The `Demo_Workspace_Overview.html` itself (already self-contained — emailable as-is).
2. The latest regression standalone HTML — pick whichever run is most recent.
3. A copy of the rule book folder zipped (governance lives in code).

Good luck with the demo.
