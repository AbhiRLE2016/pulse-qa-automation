"""
Shared regression helpers for QA1 and QA2 captures.

Output layout:
  runs/{date}/{app_slug}/{Bucket}/qNNNN_template_partN_HHMMSS.png

Capture: explicit left-panel and right-panel scrolling — for each scrollable
panel found, all other panels are reset to top and the target panel is scrolled
in 85%-overlap steps. This guarantees the full content of BOTH the left card
and the right card is captured.
"""
import os, re, sys
from datetime import datetime
from pathlib import Path

import pandas as pd
from playwright.sync_api import sync_playwright

LOADING = [
    "Analyzing results", "Fetching data", "Understanding your question",
    "Please wait",
]
# NOTE: Generic words like "Loading", "Processing", "Generating" were
# removed because they false-match against chart labels, button text, or
# inline help in Statuspage/Datadog/Jira views — keeping the wait gate
# open forever even when the response is fully rendered.
CLIENT_ERROR_PATTERNS = ["client error", "failed to fetch"]
MAX_CLIENT_ERROR_RETRIES = 2
TIMEOUT_MS = 90_000

BUCKET_RULES = [
    (r"sentinel\s*one|sentinelone", "SentinelOne"),
    (r"silverfort", "Silverfort"),
    (r"umbrella", "Umbrella"),
    (r"snyk|vulnerability dependencies", "Snyk"),
    (r"sprint", "SprintData"),
    (r"vulnerability analysis", "Vulnerabilities"),
    (r"uptime|incident|\bmtta\b|\bmttr\b|emergency change", "Statuspage"),
    (r"latency|page load", "Datadog"),
    (r"functional quality|defect", "Jira"),
    (r"code quality|code coverage|maintainability|code reliability", "Sonarqube"),
]


def slug(s, n=40):
    s = re.sub(r"[^A-Za-z0-9]+", "_", s.strip()).strip("_").lower()
    return (s[:n] or "x").rstrip("_")


def app_folder_name(app):
    """Folder-safe app name; preserves spaces for readability."""
    return re.sub(r'[<>:"/\\|?*]', "_", app).strip()


def bucket_of(q):
    s = q.lower()
    for pat, b in BUCKET_RULES:
        if re.search(pat, s):
            return b
    return "Other"


def load_apps(apps_file):
    with open(apps_file, "r", encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def build_queue(apps_file, queries_file):
    """
    For each query in queries_file:
      - If it starts with 'compare', treat as fixed (one run, app='(global)').
      - Else if it mentions 'for <known-app>' (any of the 36 apps), turn into
        a per-app template that runs for ALL 36 apps.
      - Else treat as fixed.
    """
    apps = load_apps(apps_file)
    apps_lower_to_orig = {a.lower(): a for a in apps}
    apps_sorted = sorted(apps, key=len, reverse=True)  # match longest first

    raw = []
    with open(queries_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                raw.append(line)

    per_app_templates = []
    fixed = []
    seen = set()
    for line in raw:
        ql = line.lower()
        if ql.startswith("compare "):
            fixed.append(line)
            continue
        tpl = None
        for app in apps_sorted:
            pat = re.compile(rf"\bfor\s+{re.escape(app)}\b", re.IGNORECASE)
            if pat.search(line):
                tpl = pat.sub("for {app}", line, count=1)
                break
        if tpl and tpl.lower() not in seen:
            seen.add(tpl.lower())
            per_app_templates.append(tpl)
        else:
            fixed.append(line)

    queue, qid = [], 0
    for app in apps:
        for tpl in per_app_templates:
            qid += 1
            q = tpl.format(app=app)
            queue.append({"id": qid, "app": app, "bucket": bucket_of(q),
                          "template": tpl, "query": q})
    for q in fixed:
        qid += 1
        queue.append({"id": qid, "app": "(global)", "bucket": bucket_of(q),
                      "template": q, "query": q})
    return queue, per_app_templates, fixed, apps


def load_done(progress_xlsx):
    """
    A (App, Query) pair counts as done if a previous run captured at
    least one screenshot for it — regardless of whether the wait gate
    cleanly returned OK. This preserves valid captures that were merely
    mislabeled TIMEOUT/LEFT_EMPTY/RIGHT_EMPTY by an over-strict gate.

    Rows with Screenshots == 0 (e.g. SKIPPED_CLIENT_ERROR or submit
    failures) are NOT considered done and will be retried.
    """
    if not progress_xlsx.exists():
        return set(), []
    try:
        df = pd.read_excel(progress_xlsx, sheet_name="Progress")
        rows = df.to_dict("records")
        done = set()
        for r in rows:
            try:
                shots = int(r.get("Screenshots", 0) or 0)
            except (TypeError, ValueError):
                shots = 0
            if shots > 0:
                done.add((str(r["App"]), str(r["Query"])))
        return done, rows
    except Exception:
        return set(), []


def save_progress(progress_xlsx, rows):
    try:
        df = pd.DataFrame(rows)
        cols = ["ID", "Bucket", "App", "Template", "Query", "Status",
                "Screenshots", "Files", "Timestamp", "Error"]
        df = df[[c for c in cols if c in df.columns]]
        with pd.ExcelWriter(progress_xlsx, engine="openpyxl") as w:
            df.to_excel(w, sheet_name="Progress", index=False)
    except Exception as e:
        print(f"  save ERROR: {e}")


def handle_okta(page, username, password):
    if "okta" not in page.url.lower():
        return
    print("  Okta login...")
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)
    u = page.query_selector('input[name="identifier"]') or page.query_selector('input[type="text"]')
    if u and u.is_visible():
        u.fill(username or "")
        b = page.query_selector('input[type="submit"]')
        if b: b.click(); page.wait_for_timeout(3000)
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)
    p = page.query_selector('input[type="password"]')
    if p and p.is_visible():
        p.fill(password or "")
        b = page.query_selector('input[type="submit"]')
        if b: b.click()
    try:
        page.wait_for_url("**example.internal**", timeout=45000)
    except Exception:
        pass
    page.wait_for_load_state("networkidle", timeout=30000)
    page.wait_for_timeout(5000)


def main_text(page):
    return page.evaluate("""() => {
        const m = document.querySelector('main');
        return m ? m.innerText : '';
    }""") or ""


def has_client_error(t):
    if not t:
        return False
    lo = t.lower()
    return any(p in lo for p in CLIENT_ERROR_PATTERNS)


_PANEL_FILL_JS = """() => {
    const main = document.querySelector('main');
    if (!main) return { left: 0, right: 0, mid: 0 };
    const r = main.getBoundingClientRect();
    const mid = r.left + r.width / 2;
    let left = 0, right = 0;
    const all = main.querySelectorAll('*');
    for (const el of all) {
        if (el.children.length === 0 && el.textContent) {
            const er = el.getBoundingClientRect();
            if (er.width > 0 && er.height > 0 && er.bottom > 0 && er.top < window.innerHeight + 2000) {
                const cx = er.left + er.width / 2;
                const t = el.textContent.trim().length;
                if (cx < mid) left += t; else right += t;
            }
        }
    }
    return { left, right, mid };
}"""

_LOADING_INDICATOR_JS = """() => {
    // Only flag explicit progress indicators — avoid CSS-module class
    // names like 'btn_loading_xyz123' which never disappear and would
    // hold the gate open forever.
    const selectors = [
        '[aria-busy="true"]',
        '[role="progressbar"]',
        '[role="status"][aria-live]'
    ];
    for (const s of selectors) {
        for (const el of document.querySelectorAll(s)) {
            if (el.offsetParent !== null) {
                const r = el.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) return true;
            }
        }
    }
    return false;
}"""


def wait_for_both_sides(page, max_ms=180_000,
                        min_content_chars=180,
                        sustain_ms=2000,
                        post_ready_buffer_ms=4000):
    """
    Wait until the AI response is fully rendered on BOTH the left and
    right halves of <main>.

    A render is "ready" when ALL of these hold for sustain_ms continuously:
      1. No 'client error' / 'failed to fetch' text.
      2. No LOADING phrase ('Analyzing results', 'Fetching data', ...).
      3. No visible loading/spinner/skeleton/shimmer element.
      4. Left text length >= min_content_chars AND right text length
         >= min_content_chars (each measured inside <main>).

    Once ready, sleep post_ready_buffer_ms (charts finish animating) and
    return OK. We deliberately do NOT require innerHTML stability — chart
    tick animations keep it shifting forever even after data is present.

    Returns dict: { 'status': 'OK' | 'LEFT_EMPTY' | 'RIGHT_EMPTY' |
                              'BOTH_EMPTY' | 'CLIENT_ERROR' | 'TIMEOUT',
                    'text': str, 'left_chars': int, 'right_chars': int }
    """
    elapsed = 0
    last_loading = ""
    ready_since = None
    last_L, last_R = 0, 0
    while elapsed < max_ms:
        page.wait_for_timeout(1000)
        elapsed += 1000

        text = main_text(page)
        if has_client_error(text):
            return {"status": "CLIENT_ERROR", "text": text,
                    "left_chars": 0, "right_chars": 0}

        lo = text.lower()
        hit = next((l for l in LOADING if l.lower() in lo), "")
        if hit:
            if hit != last_loading:
                print(f"    [{elapsed//1000}s] {hit}...")
                last_loading = hit
            ready_since = None
            continue

        try:
            spinner = page.evaluate(_LOADING_INDICATOR_JS)
        except Exception:
            spinner = False
        if spinner:
            ready_since = None
            continue

        try:
            fill = page.evaluate(_PANEL_FILL_JS)
        except Exception:
            fill = {"left": 0, "right": 0}
        L, R = fill.get("left", 0), fill.get("right", 0)
        last_L, last_R = L, R

        if L < min_content_chars or R < min_content_chars:
            ready_since = None
            continue

        if ready_since is None:
            ready_since = elapsed
        if elapsed - ready_since >= sustain_ms:
            print(f"    [{elapsed//1000}s] response ready (L={L} R={R} chars)")
            page.wait_for_timeout(post_ready_buffer_ms)
            return {"status": "OK", "text": text,
                    "left_chars": L, "right_chars": R}

    # Timed out — diagnose why
    text = main_text(page)
    try:
        fill = page.evaluate(_PANEL_FILL_JS)
    except Exception:
        fill = {"left": last_L, "right": last_R}
    L, R = fill.get("left", last_L), fill.get("right", last_R)
    if L < min_content_chars and R < min_content_chars:
        status = "BOTH_EMPTY"
    elif L < min_content_chars:
        status = "LEFT_EMPTY"
    elif R < min_content_chars:
        status = "RIGHT_EMPTY"
    else:
        status = "TIMEOUT"
    return {"status": status, "text": text, "left_chars": L, "right_chars": R}


def wait_for_ai(page, max_ms=180_000):
    """Backwards-compatible shim: returns response text, used for client-error check."""
    res = wait_for_both_sides(page, max_ms=max_ms)
    return res.get("text", "")


def goto_fresh(page, app_url, username, password):
    try:
        page.goto(app_url, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
    except Exception:
        pass
    page.wait_for_timeout(3000)
    if "okta" in page.url.lower():
        handle_okta(page, username, password)
    try:
        page.wait_for_load_state("networkidle", timeout=20000)
    except Exception:
        pass
    page.wait_for_timeout(1500)


def submit_query(page, q):
    try:
        inp = page.wait_for_selector(
            'input[placeholder="Ask me anything about your data..."]',
            state="visible", timeout=TIMEOUT_MS,
        )
        page.wait_for_function(
            "() => !document.querySelector('input[placeholder=\"Ask me anything about your data...\"]').disabled",
            timeout=15000,
        )
        inp.click(); inp.fill(""); inp.fill(q)
        page.wait_for_timeout(400)
        page.keyboard.press("Enter")
        return True
    except Exception as e:
        print(f"  submit ERROR: {e}")
        return False


# ------- CAPTURE: explicit Left-then-Right panel scrolling -------

_DETECT_PANELS_JS = """() => {
    const raw = [];
    const cands = document.querySelectorAll('div, section, main, aside');
    for (const el of cands) {
        const s = window.getComputedStyle(el);
        const ov = s.overflowY;
        if ((ov === 'auto' || ov === 'scroll' || ov === 'overlay') &&
            el.scrollHeight > el.clientHeight + 50 &&
            el.clientHeight >= 100 && el.offsetParent !== null) {
            const r = el.getBoundingClientRect();
            raw.push({ el, rect: r, scrollHeight: el.scrollHeight,
                       clientHeight: el.clientHeight });
        }
    }
    // Drop ancestors that contain a sibling on the same side
    const mid = window.innerWidth / 2;
    const filt = [];
    for (let i = 0; i < raw.length; i++) {
        const a = raw[i];
        const as = (a.rect.left + a.rect.width/2) < mid ? 'L' : 'R';
        let dom = false;
        for (let j = 0; j < raw.length; j++) {
            if (i === j) continue;
            const b = raw[j];
            const bs = (b.rect.left + b.rect.width/2) < mid ? 'L' : 'R';
            if (as === bs && b.el.contains(a.el) && b.el !== a.el) { dom = true; break; }
        }
        if (!dom) filt.push(a);
    }
    const res = [];
    for (let i = 0; i < filt.length; i++) {
        const p = filt[i];
        const id = 'sp_' + i;
        p.el.setAttribute('data-scroll-id', id);
        const side = (p.rect.left + p.rect.width/2) < mid ? 'L' : 'R';
        res.push({ id, side, scrollHeight: p.scrollHeight,
                   clientHeight: p.clientHeight });
    }
    return res;
}"""


def _reset_all_panels(page):
    page.evaluate("""() => {
        window.scrollTo(0, 0);
        document.querySelectorAll('[data-scroll-id]').forEach(el => {
            el.scrollTop = 0;
        });
    }""")


def capture_scrolled(page, out_dir, prefix):
    """
    Capture sequence:
      1. Initial screenshot (everything at top).
      2. For each panel detected (Left first, then Right):
           - reset all panels to top
           - scroll target panel in 85%-overlap steps to bottom
           - screenshot after each step
           - final step forced to (scrollHeight - clientHeight)
      3. Reset all panels and take a final top-of-page screenshot.
    """
    ts = datetime.now().strftime("%H%M%S")
    shots = []
    part = 0
    out_dir.mkdir(parents=True, exist_ok=True)

    def shot(tag=""):
        nonlocal part
        part += 1
        name = f"{prefix}_part{part}{('_' + tag) if tag else ''}_{ts}.png"
        try:
            page.screenshot(path=str(out_dir / name))
            shots.append(name)
        except Exception as e:
            print(f"    screenshot ERROR: {e}")

    _reset_all_panels(page)
    page.wait_for_timeout(400)
    shot("top")

    panels = page.evaluate(_DETECT_PANELS_JS) or []
    panels.sort(key=lambda p: 0 if p.get("side") == "L" else 1)

    for pnl in panels:
        pid = pnl["id"]
        side = pnl.get("side", "?")
        rem = pnl["scrollHeight"] - pnl["clientHeight"]
        if rem <= 0:
            continue
        step = max(int(pnl["clientHeight"] * 0.85), 200)
        offsets = []
        cur = 0
        while cur < rem:
            cur = min(cur + step, rem)
            offsets.append(cur)
        if not offsets or offsets[-1] < rem:
            offsets.append(rem)

        _reset_all_panels(page)
        page.wait_for_timeout(250)
        for off in offsets:
            page.evaluate(
                f"""() => {{
                    const el = document.querySelector('[data-scroll-id="{pid}"]');
                    if (el) el.scrollTop = {off};
                }}"""
            )
            page.wait_for_timeout(450)
            shot(f"{side}")

    _reset_all_panels(page)
    page.evaluate("""() => {
        document.querySelectorAll('[data-scroll-id]').forEach(el => {
            el.removeAttribute('data-scroll-id');
        });
    }""")
    return shots


def run_one(page, item, out_root, app_url, username, password):
    """Submit one query, wait until BOTH sides are fully rendered, capture."""
    qid = item["id"]; app = item["app"]; bucket = item["bucket"]
    tpl = item["template"]; q = item["query"]

    out_dir = out_root / app_folder_name(app) / bucket
    prefix = f"q{qid:04d}_{slug(tpl, 36)}"

    print(f"\n[{qid}] [{bucket}] [{app}] {q}")
    retries = 0
    res = None
    while True:
        goto_fresh(page, app_url, username, password)
        if not submit_query(page, q):
            return {"ID": qid, "Bucket": bucket, "App": app, "Template": tpl,
                    "Query": q, "Status": "ERROR", "Screenshots": 0,
                    "Files": "", "Timestamp": datetime.now().strftime("%H:%M:%S"),
                    "Error": "submit failed"}
        res = wait_for_both_sides(page)
        if res["status"] == "CLIENT_ERROR":
            retries += 1
            if retries > MAX_CLIENT_ERROR_RETRIES:
                print("  >> client error >2 - skipping")
                return {"ID": qid, "Bucket": bucket, "App": app, "Template": tpl,
                        "Query": q, "Status": "SKIPPED_CLIENT_ERROR",
                        "Screenshots": 0, "Files": "",
                        "Timestamp": datetime.now().strftime("%H:%M:%S"),
                        "Error": "client error >2 times"}
            print(f"  >> client error - refresh+retry ({retries}/{MAX_CLIENT_ERROR_RETRIES})")
            try:
                page.reload(wait_until="domcontentloaded", timeout=TIMEOUT_MS)
            except Exception:
                pass
            page.wait_for_timeout(3500)
            if "okta" in page.url.lower():
                handle_okta(page, username, password)
            continue
        break

    status = res["status"]
    L, R = res.get("left_chars", 0), res.get("right_chars", 0)

    # Capture whatever did render — even on partial-render cases — so we
    # have evidence to inspect later.
    shots = capture_scrolled(page, out_dir, prefix)
    print(f"  -> {len(shots)} shot(s) in {app}/{bucket}/  L={L} R={R}  [{status}]")

    err = ""
    if status == "OK":
        out_status = "OK"
    elif status == "LEFT_EMPTY":
        out_status = "LEFT_EMPTY"
        err = f"left side never rendered (L={L} chars, R={R} chars)"
    elif status == "RIGHT_EMPTY":
        out_status = "RIGHT_EMPTY"
        err = f"right side never rendered (L={L} chars, R={R} chars)"
    elif status == "BOTH_EMPTY":
        out_status = "BOTH_EMPTY"
        err = f"neither side rendered (L={L} chars, R={R} chars)"
    else:
        out_status = "TIMEOUT"
        err = f"render timeout (L={L} chars, R={R} chars)"

    return {"ID": qid, "Bucket": bucket, "App": app, "Template": tpl,
            "Query": q, "Status": out_status, "Screenshots": len(shots),
            "Files": ", ".join(shots[:5]),
            "Timestamp": datetime.now().strftime("%H:%M:%S"), "Error": err}


def run_regression(env_label, app_url, session_dir, username, password,
                   apps_file, queries_file, out_root, progress_xlsx,
                   inter_query_delay_seconds=0):
    """
    inter_query_delay_seconds: extra wait after each completed query before
    submitting the next one. PROD uses 10s to avoid hitting rate limits;
    QA1/QA2 use 0.
    """
    queue, templates, fixed, apps = build_queue(apps_file, queries_file)
    done, prior_rows = load_done(progress_xlsx)
    todo = [it for it in queue if (it["app"], it["query"]) not in done]

    print(f"{env_label} Regression (UI, screenshots only)")
    print(f"Target:  {app_url}")
    print(f"Session: {session_dir}")
    print(f"Queries: {queries_file}")
    print(f"Apps: {len(apps)} | Per-app templates: {len(templates)} | Fixed: {len(fixed)}")
    print(f"Total queue: {len(queue)} | Already done: {len(done)} | To run: {len(todo)}")
    print(f"Output: {out_root}")
    print("=" * 70)

    rows = list(prior_rows)
    out_root.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(session_dir),
            headless=False, slow_mo=200,
            viewport={"width": 1920, "height": 1080},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto(app_url, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
        except Exception:
            pass
        page.wait_for_timeout(4000)
        handle_okta(page, username, password)
        try:
            page.wait_for_load_state("networkidle", timeout=30000)
        except Exception:
            pass
        print(f"App ready: {page.url}\n")

        for i, item in enumerate(todo, 1):
            try:
                r = run_one(page, item, out_root, app_url, username, password)
            except Exception as e:
                print(f"  app ERROR: {e}")
                r = {"ID": item["id"], "Bucket": item["bucket"],
                     "App": item["app"], "Template": item["template"],
                     "Query": item["query"], "Status": "ERROR",
                     "Screenshots": 0, "Files": "",
                     "Timestamp": datetime.now().strftime("%H:%M:%S"),
                     "Error": str(e)[:300]}
            rows.append(r)
            save_progress(progress_xlsx, rows)
            print(f"  ({len(done) + i}/{len(queue)} total)")

            # Inter-query throttle (PROD = 10s, QA = 0)
            if inter_query_delay_seconds > 0 and i < len(todo):
                print(f"  ⏸ throttle: waiting {inter_query_delay_seconds}s before next query...")
                page.wait_for_timeout(inter_query_delay_seconds * 1000)

        try:
            ctx.close()
        except Exception:
            pass

    save_progress(progress_xlsx, rows)
    print("\n" + "=" * 70)
    ok = sum(1 for r in rows if r["Status"] == "OK")
    err = sum(1 for r in rows if r["Status"] != "OK")
    print(f"Captured: {ok} OK | {err} not-OK | Total rows: {len(rows)}")
    print(f"Progress: {progress_xlsx}")
    print(f"Screenshots root: {out_root}")
