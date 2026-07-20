"""
Single-query test — runs 'Code quality of sfdc' and captures
full scrolled screenshots of both left and right panels.
Output goes to evidence/dummy_test/
"""

import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR.parent / ".env")

APP_URL = "https://pulse.example.internal"
USERNAME = os.getenv("APP_USERNAME")
PASSWORD = os.getenv("APP_PASSWORD")
SESSION_DIR = BASE_DIR.parent / "session_data"
EVIDENCE_DIR = BASE_DIR / "evidence" / "dummy_test"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

TIMEOUT_MS = 90_000
QUERY = "Code quality of sfdc"


def handle_okta_login(page):
    if "okta" not in page.url.lower():
        print("  Already authenticated — skipping Okta login.")
        return
    print("  Okta login page detected. Authenticating...")
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)
    username_field = (
        page.query_selector('input[name="identifier"]')
        or page.query_selector('input[type="text"]')
    )
    if username_field and username_field.is_visible():
        username_field.fill(USERNAME)
        print(f"    Entered username: {USERNAME}")
        next_btn = page.query_selector('input[type="submit"]')
        if next_btn:
            next_btn.click()
            print("    Clicked 'Next'")
            page.wait_for_timeout(3000)
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)
    password_field = page.query_selector('input[type="password"]')
    if password_field and password_field.is_visible():
        password_field.fill(PASSWORD)
        print("    Entered password")
        verify_btn = page.query_selector('input[type="submit"]')
        if verify_btn:
            verify_btn.click()
            print("    Clicked 'Verify'")
    try:
        page.wait_for_url("**example.internal**", timeout=45000)
    except Exception:
        print(f"    Warning: still on {page.url}")
    page.wait_for_load_state("networkidle", timeout=30000)
    page.wait_for_timeout(5000)
    print(f"  Login complete. URL: {page.url}")


LOADING_INDICATORS = [
    "Analyzing results", "Fetching data", "Understanding your question",
    "Loading", "Processing", "Generating", "Please wait",
]


def is_still_loading(text):
    lower = text.lower()
    return any(ind.lower() in lower for ind in LOADING_INDICATORS)


def wait_for_ai_summary(page):
    elapsed = 0
    poll = 3000
    max_wait = 120_000
    last_status = ""
    while elapsed < max_wait:
        page.wait_for_timeout(poll)
        elapsed += poll
        panel_text = page.evaluate("""() => {
            const main = document.querySelector('main');
            if (!main) return '';
            const allDivs = [...main.querySelectorAll('div')];
            for (const div of allDivs) {
                const inner = div.innerText || '';
                if (inner.includes('Data Insights') &&
                    inner.length > 50 && inner.length < 10000 &&
                    div.offsetParent !== null) {
                    if (!inner.includes('Application Information') &&
                        !inner.includes('Code Quality Trends')) {
                        return inner;
                    }
                }
            }
            return main.innerText || '';
        }""")
        if is_still_loading(panel_text):
            for ind in LOADING_INDICATORS:
                if ind.lower() in panel_text.lower():
                    if ind != last_status:
                        print(f"    [{elapsed // 1000}s] {ind}...")
                        last_status = ind
                    break
            continue
        if len(panel_text) > 250:
            print(f"    [{elapsed // 1000}s] AI summary complete.")
            return panel_text.strip()
        if elapsed < 15_000:
            continue
        print(f"    [{elapsed // 1000}s] Summary short ({len(panel_text)} chars), capturing.")
        return panel_text.strip()
    print(f"    [{elapsed // 1000}s] Timeout. Capturing current state.")
    return page.evaluate("() => { const m = document.querySelector('main'); return m ? m.innerText : ''; }").strip()


def run_test():
    print(f"Query: {QUERY}")
    print(f"Evidence folder: {EVIDENCE_DIR}")
    print("-" * 60)

    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(SESSION_DIR),
            headless=False,
            slow_mo=300,
            viewport={"width": 1920, "height": 1080},
        )
        page = context.pages[0] if context.pages else context.new_page()

        # Navigate and login
        page.goto(APP_URL, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
        page.wait_for_timeout(3000)
        handle_okta_login(page)
        if "example.internal" not in page.url:
            page.goto(APP_URL, wait_until="networkidle", timeout=TIMEOUT_MS)
            page.wait_for_timeout(5000)
        print(f"App ready at: {page.url}")

        # Click Home to reset
        home_btn = page.query_selector('button:has-text("Home")')
        if home_btn and home_btn.is_visible():
            home_btn.click()
            page.wait_for_timeout(2000)

        # Submit query
        search_input = page.wait_for_selector(
            'input[placeholder="Ask me anything about your data..."]',
            state="visible", timeout=TIMEOUT_MS,
        )
        search_input.click()
        search_input.fill("")
        search_input.fill(QUERY)
        page.wait_for_timeout(500)
        page.keyboard.press("Enter")
        print("  Query submitted. Waiting for AI summary...")

        # Wait for AI summary
        summary_text = wait_for_ai_summary(page)
        print(f"  AI summary captured ({len(summary_text)} chars)")

        # Wait for visualization panel
        print("  Waiting for visualization panel...")
        try:
            page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        page.wait_for_timeout(5000)

        # ---- FULL SCROLLED SCREENSHOTS ----
        print("  Capturing full scrolled screenshots...")
        ts_str = datetime.now().strftime('%Y%m%d_%H%M%S')
        viewport_h = page.viewport_size["height"]
        viewport_w = page.viewport_size["width"]
        shot_names = []
        part_num = 0

        # Reset all scrolls to top
        page.evaluate("""() => {
            window.scrollTo(0, 0);
            document.querySelectorAll('*').forEach(el => { el.scrollTop = 0; });
        }""")
        page.wait_for_timeout(500)

        # 1. Initial viewport screenshot (everything at top)
        part_num += 1
        shot_name = f"sfdc_test_part{part_num}_{ts_str}.png"
        page.screenshot(path=str(EVIDENCE_DIR / shot_name))
        shot_names.append(shot_name)
        print(f"    Part {part_num}: Initial viewport (all panels at top)")

        # 2. Discover scrollable panels — filter out nested children
        scroll_panels = page.evaluate("""() => {
            const raw = [];
            const candidates = document.querySelectorAll('div, section, main, aside');
            for (const el of candidates) {
                const style = window.getComputedStyle(el);
                const overflowY = style.overflowY;
                const hasScroll = (overflowY === 'auto' || overflowY === 'scroll' || overflowY === 'overlay');
                const scrollable = el.scrollHeight > el.clientHeight + 50;
                if (hasScroll && scrollable && el.clientHeight >= 100 && el.offsetParent !== null) {
                    const rect = el.getBoundingClientRect();
                    raw.push({ el, rect, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight });
                }
            }

            // Remove nested panels: if panel A contains panel B, keep A (the outer one)
            // unless B is on the opposite side of the screen (left vs right)
            const midX = window.innerWidth / 2;
            const filtered = [];
            for (let i = 0; i < raw.length; i++) {
                const a = raw[i];
                const aSide = (a.rect.left + a.rect.width / 2) < midX ? 'L' : 'R';
                let dominated = false;
                for (let j = 0; j < raw.length; j++) {
                    if (i === j) continue;
                    const b = raw[j];
                    const bSide = (b.rect.left + b.rect.width / 2) < midX ? 'L' : 'R';
                    // If same side and b contains a, a is dominated
                    if (aSide === bSide && b.el.contains(a.el) && b.el !== a.el) {
                        dominated = true;
                        break;
                    }
                }
                if (!dominated) filtered.push(a);
            }

            // Tag them and return info
            const results = [];
            for (let i = 0; i < filtered.length; i++) {
                const p = filtered[i];
                const id = 'sp_' + i;
                p.el.setAttribute('data-scroll-id', id);
                const side = (p.rect.left + p.rect.width / 2) < midX ? 'LEFT' : 'RIGHT';
                results.push({
                    id, side,
                    scrollHeight: p.scrollHeight,
                    clientHeight: p.clientHeight,
                    left: Math.round(p.rect.left),
                    width: Math.round(p.rect.width),
                    cls: (p.el.className || '').toString().substring(0, 80),
                });
            }
            return results;
        }""")

        print(f"    Found {len(scroll_panels)} scrollable panel(s) after dedup:")
        for p in scroll_panels:
            print(f"      [{p['side']}] id={p['id']} scrollH={p['scrollHeight']} clientH={p['clientHeight']} w={p['width']} cls={p['cls'][:50]}")

        # 3. Scroll each panel independently — reset others before each
        for panel in scroll_panels:
            panel_id = panel["id"]
            remaining = panel["scrollHeight"] - panel["clientHeight"]
            step_size = panel["clientHeight"]
            steps = max(1, -(-remaining // step_size))
            side = panel["side"]

            # Reset ALL panels to top before scrolling this one
            page.evaluate("""() => {
                document.querySelectorAll('[data-scroll-id]').forEach(el => { el.scrollTop = 0; });
            }""")
            page.wait_for_timeout(300)

            for step in range(1, steps + 1):
                scroll_pos = step * step_size
                page.evaluate(f"""() => {{
                    const el = document.querySelector('[data-scroll-id="{panel_id}"]');
                    if (el) el.scrollTop = {scroll_pos};
                }}""")
                page.wait_for_timeout(600)

                part_num += 1
                shot_name = f"sfdc_test_part{part_num}_{ts_str}.png"
                page.screenshot(path=str(EVIDENCE_DIR / shot_name))
                shot_names.append(shot_name)
                print(f"    Part {part_num}: {side} panel ({panel_id}) scroll {step}/{steps}")

        # 4. Reset and clean up
        page.evaluate("""() => {
            window.scrollTo(0, 0);
            document.querySelectorAll('[data-scroll-id]').forEach(el => {
                el.scrollTop = 0;
                el.removeAttribute('data-scroll-id');
            });
        }""")

        print(f"\n  TOTAL SCREENSHOTS: {part_num}")
        for s in shot_names:
            print(f"    -> {s}")

        context.close()

    print("\nDone.")


if __name__ == "__main__":
    run_test()
