"""
Convert a comparison HTML report into a single self-contained file
by inlining every referenced image as a base64 data: URI.

Usage:
    python make_standalone_report.py 06-05-2026
    # produces:
    #   runs/06-05-2026/comparison/QA2_vs_PROD_Smoke_Comparison_standalone.html
    #   runs/06-05-2026/comparison/QA1_vs_QA2_vs_PROD_Smoke_Comparison_standalone.html

Both standalone files are completely portable — copy or email them to anyone
and the screenshots render without needing the surrounding folder structure.
"""

import base64
import re
import sys
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent
RUN_DATE = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%d-%m-%Y")
COMPARISON_DIR = BASE / "runs" / RUN_DATE / "comparison"

REPORTS = [
    COMPARISON_DIR / "QA2_vs_PROD_Smoke_Comparison.html",
    COMPARISON_DIR / "QA1_vs_QA2_vs_PROD_Smoke_Comparison.html",
]


def png_to_data_uri(path: Path) -> str | None:
    if not path.exists():
        return None
    try:
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    except Exception as e:
        print(f"  Failed to read {path}: {e}")
        return None


def inline_images(html_path: Path) -> Path:
    if not html_path.exists():
        print(f"Skip — not found: {html_path}")
        return None

    html = html_path.read_text(encoding="utf-8")
    base_dir = html_path.parent  # comparison/ folder

    # Find every relative path that looks like a screenshot reference.
    # Pattern matches both <img src="..."> and <a href="..."> with PNG paths.
    pattern = re.compile(r'(?:src|href)="((?:\.\./)?[^"]+\.png)"')
    refs = sorted(set(pattern.findall(html)))
    print(f"  Found {len(refs)} unique image references")

    cache: dict[str, str] = {}
    converted = 0
    missing = 0
    for ref in refs:
        # Resolve to filesystem path relative to the HTML's location
        candidate = (base_dir / ref).resolve()
        data_uri = png_to_data_uri(candidate)
        if data_uri:
            cache[ref] = data_uri
            converted += 1
        else:
            missing += 1
            print(f"  MISSING: {candidate}")

    # Replace each reference. Sort by length (longest first) so we don't
    # accidentally substring-match a shorter path inside a longer one.
    for ref in sorted(cache.keys(), key=len, reverse=True):
        html = html.replace(f'"{ref}"', f'"{cache[ref]}"')

    # Add a banner at the top reminding the reader this is a portable copy
    banner = (
        '<div style="background:#1e1b4b;color:#a5b4fc;padding:10px 32px;'
        'font-size:12px;font-family:system-ui;border-bottom:1px solid #312e81;">'
        f'Self-contained report &middot; All screenshots embedded inline &middot; '
        f'Generated {datetime.now().strftime("%Y-%m-%d %H:%M")} '
        '&middot; Safe to email or attach to chat.'
        '</div>'
    )
    html = html.replace('<body>', f'<body>\n{banner}', 1)

    out_path = html_path.with_name(html_path.stem + "_standalone.html")
    out_path.write_text(html, encoding="utf-8")
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"  Wrote {out_path.name} ({size_mb:.1f} MB, {converted} images embedded, {missing} missing)")
    return out_path


def main():
    print(f"Building standalone reports for {RUN_DATE}...")
    print(f"Source folder: {COMPARISON_DIR}")
    for report in REPORTS:
        print(f"\nProcessing: {report.name}")
        inline_images(report)
    print("\nDone. Standalone files are next to the originals — share those instead.")


if __name__ == "__main__":
    main()
