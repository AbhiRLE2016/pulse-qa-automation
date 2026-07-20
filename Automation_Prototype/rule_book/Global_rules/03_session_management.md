# Session Management — Okta SSO + Persistent Contexts

## Session directories (one per environment)

| Env  | Path                              | Notes                                                  |
|------|-----------------------------------|--------------------------------------------------------|
| QA1  | `Automation_Prototype/session_data/`     | Original; was used by `validator.py` before env-aware split |
| QA2  | `Automation_Prototype/session_data_qa2/` | Used by `validator_env.py qa2`                         |
| PROD | `Automation_Prototype/session_data_prod/` | Used by `validator_env.py prod`                        |

Each is a Playwright **persistent context** — cookies, local storage, and cached Okta tokens live there. Re-launches reuse the existing session, avoiding re-login on every run.

## Launch flag
```python
context = pw.chromium.launch_persistent_context(
    user_data_dir=str(SESSION_DIR),
    headless=False,
    slow_mo=300,
    viewport={"width": 1920, "height": 1080},
)
```

`headless=False` is **deliberate** — when MFA is required on first PROD login, the user needs to see the browser to approve the push notification.

## Okta 2-step login flow
The login page detects: `if "okta" in page.url.lower()`.

1. **Step 1 — Username:** fill `input[name="identifier"]` (or fallback to `input[type="text"]`), click `input[type="submit"]` ("Next"), wait 3s.
2. **Step 2 — Password:** fill `input[type="password"]`, click `input[type="submit"]` ("Verify").
3. **Wait for redirect:** `page.wait_for_url("**example.internal**", timeout=45000)`.
4. **Settle:** `page.wait_for_load_state("networkidle", timeout=30000)` + 5s extra.

If the URL still shows Okta after 45s, it likely means MFA is required. The validator logs a warning but proceeds — the user must complete MFA manually in the visible browser.

## Credentials
- **QA1 + QA2:** `APP_USERNAME` and `APP_PASSWORD` in `Automation_Prototype/.env`.
- **PROD:** sourced from `.env` (`PROD_APP_USERNAME` / `PROD_APP_PASSWORD`). Different account from QA.

## Session expiry mid-run
If a query lands and the page redirects to Okta (session timed out):
- The `navigate_to_home` helper detects this and re-runs the Okta flow before continuing.
- Same recovery happens after a client-error refresh.

## Parallel runs across envs
Two envs can run **simultaneously** because they use **separate session dirs** and **separate browser instances**. Confirmed: QA1 + QA2 + PROD can all run in parallel as 3 visible Chromium windows on the same machine.

## What NOT to do
- **Do not** delete a session_data folder unless the user explicitly says to log out. Even a mostly-fine session is faster than a fresh login.
- **Do not** share session dirs across envs — that breaks the cookie scoping.
- **Do not** run two Playwright instances against the **same** session dir — the user-data-dir lock will fail or corrupt.
