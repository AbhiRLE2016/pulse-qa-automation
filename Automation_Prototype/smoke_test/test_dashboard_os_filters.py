"""
Dashboard OS-Filter Test — Umbrella + SentinelOne (QA1)
========================================================
Submits one dashboard query each, waits for the visualization panel to render,
then clicks the OS filter dropdown and iterates All / Windows / Linux / macOS,
capturing a full-page screenshot for each filter state.

Output: smoke_test/evidence/{date}/_dashboard_os_filters/
        {Tool}_{state}_{HHMMSS}.png

This is a focused test, separate from validator.py — it only exercises the
2 dashboard queries × 4 filter states = 8 captures total. ~3 min.
"""
import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent
load_dotenv(BASE.parent / ".env")

APP_URL = "https://pulse.example.internal"
USERNAME = os.getenv("APP_USERNAME")
PASSWORD = os.getenv("APP_PASSWORD")
SESSION_DIR = BASE.parent / "session_data"

RUN_DATE = datetime.now().strftime("%d-%m-%Y")
OUT_DIR = BASE / "evidence" / RUN_DATE / "_dashboard_os_filters"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TIMEOUT_MS = 90_000

DASHBOARDS = [
    ("Umbrella", "Umbrella dashboard"),
    ("SentinelOne", "SentinelOne dashboard"),
]

# Filter states to capture. "default" is whatever the dashboard opens with.
OS_STATES = ["Windows", "Linux", "macOS"]


def handle_okta_login(page):
    if "okta" not in page.url.lower():
        return
    print("  Okta login...")
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)
    u = page.query_selector('input[name="identifier"]') or page.query_selector('input[type="text"]')
    if u and u.is_visible():
        u.fill(USERNAME or "")
        b = page.query_selector('input[type="submit"]')
        if b:
            b.click()
            page.wait_for_timeout(3000)
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)
    p = page.query_selector('input[type="password"]')
    if p and p.is_visible():
        p.fill(PASSWORD or "")
        b = page.query_selector('input[type="submit"]')
        if b:
            b.click()
    try:
        page.wait_for_url("**example.internal**", timeout=45000)
    except Exception:
        pass
    page.wait_for_load_state("networkidle", timeout=30000)
    page.wait_for_timeout(5000)


def submit_query(page, query):
    inp = page.wait_for_selector(
        'input[placeholder="Ask me anything about your data..."]',
        state="visible", timeout=TIMEOUT_MS,
    )
    page.wait_for_function(
        "() => !document.querySelector('input[placeholder=\"Ask me anything about your data...\"]').disabled",
        timeout=15000,
    )
    inp.click()
    inp.fill("")
    inp.fill(query)
    page.wait_for_timeout(500)
    page.keyboard.press("Enter")


def wait_for_dashboard(page, max_ms=90_000):
    """Wait until the visualization panel has rendered dashboard content."""
    markers = ["Endpoints Footprint", "Compliance Summary",
               "Workstation Coverage", "Coverage & Compliance Trend",
               "Non-Compliant Workstations"]
    elapsed = 0
    while elapsed < max_ms:
        page.wait_for_timeout(2000)
        elapsed += 2000
        text = page.evaluate("() => document.body.innerText || ''")
        if any(m in text for m in markers):
            print(f"    [{elapsed//1000}s] dashboard rendered")
            return True
    print(f"    [{elapsed//1000}s] timeout — dashboard markers not found")
    return False


def capture(page, prefix, label):
    name = f"{prefix}_{label.replace(' ', '_').lower()}_{datetime.now().strftime('%H%M%S')}.png"
    page.screenshot(path=str(OUT_DIR / name), full_page=True)
    return name


def find_os_dropdown_trigger(page):
    """Find the OS filter pill ('All Operating Systems' or current OS) at the
    top of the visualization panel. Returns a Playwright handle or None.

    Tight match: only elements whose text is EXACTLY 'All Operating Systems'
    or one of the OS names — avoids matching big cards or unrelated buttons."""
    handle = page.evaluate_handle("""() => {
        const exactMatches = ['All Operating Systems', 'All OS',
                              'Windows', 'Linux', 'macOS', 'Mac OS'];
        const all = Array.from(document.querySelectorAll('*'));
        const matches = [];
        for (const el of all) {
            if (el.children.length > 0) continue;  // leaf nodes only
            if (el.offsetParent === null) continue;
            const r = el.getBoundingClientRect();
            if (r.width === 0 || r.height === 0) continue;
            if (r.width > 250 || r.height > 60) continue;  // not a pill if huge
            const txt = (el.innerText || el.textContent || '').trim();
            if (exactMatches.includes(txt)) {
                // Prefer the closest clickable ancestor
                let target = el;
                while (target && target.tagName !== 'BUTTON' &&
                       target.getAttribute('role') !== 'button' &&
                       !target.onclick) {
                    if (target.parentElement && target.parentElement.children.length < 5) {
                        target = target.parentElement;
                    } else {
                        break;
                    }
                }
                matches.push({ el: target || el, txt, x: r.left, y: r.top });
            }
        }
        // Prefer top-of-panel pills (lower y, ideally on the right side)
        matches.sort((a, b) => a.y - b.y);
        return matches.length ? matches[0].el : null;
    }""")
    if handle:
        try:
            el = handle.as_element()
            if el:
                return el
        except Exception:
            pass
    return None


def click_os_option(page, os_name):
    """After dropdown is opened, find a small visible element whose text is
    exactly the OS name (the menu option), and click it."""
    aliases = {
        "Windows": ["Windows"],
        "Linux": ["Linux"],
        "macOS": ["macOS", "Mac OS", "MacOS"],
    }
    for alias in aliases.get(os_name, [os_name]):
        # JS find: small visible element with exact text match, prefer one
        # that appeared after dropdown was opened (newly visible).
        handle = page.evaluate_handle(f"""() => {{
            const target = '{alias}';
            const candidates = Array.from(document.querySelectorAll('*'));
            const matches = [];
            for (const el of candidates) {{
                if (el.children.length > 0) continue;
                if (el.offsetParent === null) continue;
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) continue;
                if (r.width > 200 || r.height > 50) continue;
                const txt = (el.innerText || el.textContent || '').trim();
                if (txt === target) {{
                    matches.push({{ el, x: r.left, y: r.top }});
                }}
            }}
            // Prefer matches near the top-right (where the dropdown opens)
            matches.sort((a, b) => a.y - b.y);
            return matches.length ? matches[0].el : null;
        }}""")
        try:
            el = handle.as_element() if handle else None
            if el:
                el.click(timeout=5000)
                return True
        except Exception:
            continue
    return False


def select_os(page, os_name):
    trigger = find_os_dropdown_trigger(page)
    if trigger is None:
        print(f"    [{os_name}] dropdown trigger not found")
        return False
    try:
        trigger.click()
        page.wait_for_timeout(1500)
    except Exception as e:
        print(f"    [{os_name}] trigger click failed: {e}")
        return False
    ok = click_os_option(page, os_name)
    if not ok:
        print(f"    [{os_name}] option click failed")
        # Press Escape to close dropdown
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        return False
    page.wait_for_timeout(3500)  # let chart re-render
    return True


def main():
    print(f"Dashboard OS-Filter Test (QA1)")
    print(f"Target : {APP_URL}")
    print(f"Output : {OUT_DIR}")
    print(f"Dashboards: {len(DASHBOARDS)} × {1 + len(OS_STATES)} states = {len(DASHBOARDS) * (1 + len(OS_STATES))} captures")
    print("=" * 60)

    captures = []
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(SESSION_DIR),
            headless=False, slow_mo=200,
            viewport={"width": 1920, "height": 1080},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        try:
            page.goto(APP_URL, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
        except Exception as e:
            print(f"goto failed: {e}")
            try:
                ctx.close()
            except Exception:
                pass
            return
        page.wait_for_timeout(4000)
        handle_okta_login(page)
        try:
            page.wait_for_load_state("networkidle", timeout=30000)
        except Exception:
            pass
        print(f"App ready: {page.url}\n")

        for tool, query in DASHBOARDS:
            print(f"=== {tool}: '{query}' ===")
            try:
                page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
            except Exception:
                pass
            page.wait_for_timeout(3000)
            home_btn = page.query_selector('button:has-text("Home")')
            if home_btn and home_btn.is_visible():
                home_btn.click()
                page.wait_for_timeout(2000)

            try:
                submit_query(page, query)
                print("  query submitted")
            except Exception as e:
                print(f"  submit failed: {e}")
                continue

            wait_for_dashboard(page)
            page.wait_for_timeout(5000)

            # Default state
            name = capture(page, tool, "default")
            captures.append((tool, "default", name))
            print(f"  default capture: {name}")

            for os_name in OS_STATES:
                ok = select_os(page, os_name)
                print(f"  {os_name} filter applied: {ok}")
                page.wait_for_timeout(2000)
                name = capture(page, tool, os_name)
                captures.append((tool, os_name, name))
                print(f"  {os_name} capture: {name}")

            print()

        try:
            ctx.close()
        except Exception:
            pass

    print("=" * 60)
    print(f"Done. {len(captures)} screenshots saved to:")
    print(f"  {OUT_DIR}")
    for tool, state, name in captures:
        print(f"  - {tool:12s} / {state:8s} → {name}")


if __name__ == "__main__":
    main()
