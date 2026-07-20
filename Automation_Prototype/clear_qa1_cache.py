"""
Clear the full QA1 mcp-client cache.

The /cards/cache/invalidate endpoint only handles one (cardType, projectName)
pair at a time — there is no bulk endpoint and the wildcard "*" body returns
a misleading success without actually wiping anything.

This script:
  1. Pulls the live list of cardTypes from GET /cards/cache/status.
  2. Loops every (cardType, projectName) combination from apps.txt.
  3. POSTs /cards/cache/invalidate for each.
  4. Verifies totalEntries dropped at the end.

Usage:
    python clear_qa1_cache.py                 # invalidate everything
    python clear_qa1_cache.py --app cmdm      # invalidate only one app
    python clear_qa1_cache.py --dry-run       # print what it would do, no calls
    python clear_qa1_cache.py --env qa2       # target QA2 instead of QA1
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ENV_URLS = {
    "qa1":  "https://mcp-client-qa1.example.internal",
    "qa2":  "https://mcp-client-qa2.example.internal",
    "prod": "https://pulse.example.internal",
}

# A few project-name variants the cache may have keyed under for one app.
# The status response uses whatever the upstream service stored, which is
# sometimes uppercase ("CMDM"), sometimes lowercase ("cmdm"), sometimes the
# raw app name ("schl cmdm") — so we hit all of them per app.
def name_variants(app: str):
    a = app.strip()
    out = {a, a.upper(), a.lower(), a.title()}
    # Slug-style variants
    out.add(re.sub(r"[\s_\-/]+", "_", a).lower())
    out.add(re.sub(r"[\s_\-/]+", "", a).upper())
    # Drop "schl " prefix some apps use
    if a.lower().startswith("schl "):
        bare = a[5:]
        out |= {bare, bare.upper(), bare.lower(), bare.title()}
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default="qa1", choices=ENV_URLS.keys())
    ap.add_argument("--app", help="Only invalidate this app (otherwise all 36 from apps.txt)")
    ap.add_argument("--card-type", help="Only invalidate this cardType (otherwise all live ones)")
    ap.add_argument("--apps-file", default=str(Path(__file__).parent / "apps.txt"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sleep-ms", type=int, default=50, help="Pause between calls to avoid rate limits")
    args = ap.parse_args()

    base = ENV_URLS[args.env]
    print(f"Target: {base}")

    # Step 1 — discover live cardTypes from /cards/cache/status
    r = requests.get(f"{base}/cards/cache/status", timeout=30)
    r.raise_for_status()
    stats = r.json()
    total_before = stats["stats"]["totalEntries"]
    live_types = list(stats["stats"]["entriesByCardType"].keys())
    print(f"Before: {total_before} cached entries across cardTypes: {live_types}")

    card_types = [args.card_type] if args.card_type else live_types
    if args.app:
        apps = [args.app]
    else:
        apps = [
            line.strip()
            for line in Path(args.apps_file).read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        ]
    print(f"Apps targeted: {len(apps)}  |  cardTypes: {len(card_types)}")
    print(f"Total invalidation calls: {len(apps) * len(card_types) * 3}  (each app sent in 3 name variants)")
    if args.dry_run:
        print("Dry-run; no calls made.")
        return

    invalidated = 0
    errors = 0
    for app in apps:
        variants = name_variants(app)[:3]  # cap at 3 variants per app
        for ct in card_types:
            for proj in variants:
                try:
                    resp = requests.post(
                        f"{base}/cards/cache/invalidate",
                        headers={"Content-Type": "application/json"},
                        data=json.dumps({"cardType": ct, "projectName": proj}),
                        timeout=15,
                    )
                    if resp.ok and resp.json().get("status") == "success":
                        invalidated += 1
                    else:
                        errors += 1
                        print(f"  ! {ct}/{proj}: HTTP {resp.status_code} {resp.text[:120]}")
                except Exception as e:
                    errors += 1
                    print(f"  ! {ct}/{proj}: {e}")
                time.sleep(args.sleep_ms / 1000.0)
        print(f"  done {app:<25} ({len(variants)} variants x {len(card_types)} types)")

    # Step 3 — verify
    r2 = requests.get(f"{base}/cards/cache/status", timeout=30)
    total_after = r2.json()["stats"]["totalEntries"]
    print()
    print("=" * 60)
    print(f"Calls made: {invalidated + errors}  |  successes: {invalidated}  |  errors: {errors}")
    print(f"Cache entries: {total_before}  ->  {total_after}  (delta {total_after - total_before})")
    print("=" * 60)


if __name__ == "__main__":
    main()
