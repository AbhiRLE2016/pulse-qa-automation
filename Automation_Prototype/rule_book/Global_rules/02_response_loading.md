# Response Loading Rules — When Is the AI Done Thinking?

The Annotet Pulse AI goes through staged loading: **Understanding → Fetching → Analyzing → Done**. The validator must wait through all stages before extracting text or capturing screenshots.

## Loading indicators (stop polling when ALL are gone)

| Phase                          | Indicator string             |
|--------------------------------|------------------------------|
| Understanding the question     | `Understanding your question` |
| Fetching data                  | `Fetching data`               |
| Analyzing                      | `Analyzing results`           |
| Generic                        | `Loading`, `Processing`, `Generating`, `Please wait` |
| Newer phrase observed in PROD  | `Determining what data to fetch` |

Detection: if `panel_text.lower()` contains any of the phrases above, keep waiting.

## Polling cadence
- Poll every **3 seconds** (`AI_SUMMARY_POLL_INTERVAL = 3_000`).
- Default ceiling: **120 seconds** (`AI_SUMMARY_MAX_WAIT`).
- Re-run ceiling: **180 seconds** (in `rerun_failed_queries.py`).

## What to capture as the panel text
The poll reads the left-panel content with this priority:
1. The `Data Insights` div inside `<main>`, if it has length 50–10000 chars and is visible, and **doesn't** include `Application Information` or `Code Quality Trends` (which would make it the wrapper, not the insights pane).
2. Falls back to the entire `<main>` innerText.

## When the timeout fires
If the loading indicators **never go away** within 120s:
- The validator captures whatever's in the panel and logs `[120s] Timeout reached. Capturing current state.`
- The captured text will likely include the lingering loading phrase.
- This is a soft failure — the row gets a verdict, but it should be re-run later (`rerun_failed_queries.py`).

## When the body looks short
After the loading text disappears, if `len(panel_text) < 250` AND less than 15s elapsed, keep polling. The summary may still be expanding. After 15s, accept what's there.

## Slow buckets — extra cushion
After loading completes, slow-render buckets need extra time for the right-side charts to draw:

| Bucket          | Cushion |
|-----------------|---------|
| SentinelOne     | 8 s     |
| Umbrella        | 8 s     |
| Snyk            | 8 s     |
| Vulnerabilities | 8 s     |
| Silverfort      | 8 s     |
| Everything else | 5 s     |

The cushion happens **before** screenshots are taken.

## Network idle gate
Before the cushion, also wait `page.wait_for_load_state("networkidle", timeout=20000)`. This catches lingering XHRs that aren't reflected in the loading-text indicators.

## Detecting "still loading" content
Even after the validator says "AI summary complete", the captured body may include phrases like:
- `Determining what data to fetch...`
- `Analyzing results...`
- `Visualization is loading...`

If the body text starts with any of these and is shorter than 500 chars, treat the response as **incomplete** and re-run.

## Distinguishing "stuck loading" from intentional placeholder
| Pattern                                                                         | Meaning                            | Action       |
|---------------------------------------------------------------------------------|------------------------------------|--------------|
| `📊 Your … dashboard visualization is loading on the right panel.`                | Intentional dashboard pointer.     | Keep as-is. |
| `Determining what data to fetch…` / `Analyzing results…` (no full body after)   | Genuinely stuck mid-load.          | Re-run.     |
| `I'm sorry, but your current role does not have access`                         | RBAC denial.                       | Keep as-is. |
| `Status: ⚙️ Not Configured`                                                       | App lacks integration.             | Keep as-is. |
