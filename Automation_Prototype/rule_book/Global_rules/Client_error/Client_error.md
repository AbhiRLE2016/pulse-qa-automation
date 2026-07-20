# Client Error — Refresh and Retry

> Reference images: [`Client_error.png`](Client_error.png), [`Client_error_2.png`](Client_error_2.png)

## What it looks like
A "client error" or HTTP error banner appears in the response area. Sometimes the **right panel renders correctly** but the **left panel still shows the error message** — that's `Client_error_2.png`. That partial state still counts as a client error.

## Detection rule
Scan `document.body.innerText` (lowercased) for any of:

| Pattern              | Notes                                         |
|----------------------|-----------------------------------------------|
| `client error`       | most common                                    |
| `http error`         | direct HTTP failure                            |
| `status: 4`          | covers 4xx                                     |
| `status: 5`          | covers 5xx                                     |
| `error 4`            | alternate phrasing                             |
| `error 5`            | alternate phrasing                             |
| `something went wrong` | generic fallback message                     |

If **any** of these appears, treat the response as failed and trigger the recovery flow.

## Recovery flow
1. **Refresh the page** — `page.reload(wait_until="networkidle", timeout=30000)`.
2. **Wait 3 seconds** for the chat input to become interactive.
3. **Re-run Okta login if the session expired** — if `page.url.lower()` contains `okta`, walk through the username → Next → password → Verify steps again, then `page.goto(APP_URL)`.
4. **Re-submit the same query** from where the failure happened. Do **not** skip the query.
5. Repeat up to **3 times** (initial attempt + 2 retries in the standard runner; +3 retries in `rerun_failed_queries.py`).
6. After 3 failed attempts → record `Status = Error`, move to the next query in the queue. **Do not stall the entire run** waiting for one query.

## Special case — Right panel up, left panel still erroring
If the right side rendered the dashboard but the left side shows the client error, that's still a failure. Refresh and retry exactly as above.

## Important — never treat client error as a passable response
A client error is **not** a Pass/Warning/Defect — it's an `Error`. The Excel/HTML report's `Status` column should reflect that, not the audit verdict.
