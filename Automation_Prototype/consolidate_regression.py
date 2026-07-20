"""
Consolidate QA1 / QA2 / PROD regression outputs into a single global folder.

Source layout (written by each {env}_regression/run_{env}_regression.py):
    qa1_regression/runs/{DD-MM-YYYY}/
    qa2_regression/runs/{DD-MM-YYYY}/
    prod_regression/runs/{DD-MM-YYYY}/

Target layout (consolidated under a single roof):
    regression/runs/{DD-MM-YYYY}/qa1/
    regression/runs/{DD-MM-YYYY}/qa2/
    regression/runs/{DD-MM-YYYY}/prod/

Idempotent — safe to re-run while regression jobs are still in progress; only
new / updated files get copied.

Usage:
    python consolidate_regression.py [DD-MM-YYYY]
"""

import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent
RUN_DATE = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%d-%m-%Y")
TARGET_ROOT = BASE / "regression" / "runs" / RUN_DATE


def consolidate_env(env: str):
    src_dir = BASE / f"{env}_regression" / "runs" / RUN_DATE
    if not src_dir.exists():
        print(f"  {env.upper()}: no source data at {src_dir} — skipping.")
        return

    dst_dir = TARGET_ROOT / env
    dst_dir.mkdir(parents=True, exist_ok=True)

    # Walk every file under the source directory and copy to the same relative
    # path under destination — preserving the {app}/{Bucket}/{file}.png structure.
    copied = 0
    skipped_unchanged = 0
    for src_file in src_dir.rglob("*"):
        if not src_file.is_file():
            continue
        rel = src_file.relative_to(src_dir)
        dst_file = dst_dir / rel
        # Skip if destination already exists with same size + mtime (cheap check)
        if dst_file.exists() and dst_file.stat().st_size == src_file.stat().st_size \
                and dst_file.stat().st_mtime >= src_file.stat().st_mtime:
            skipped_unchanged += 1
            continue
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)
        copied += 1

    print(f"  {env.upper()}: copied {copied} new/updated files, {skipped_unchanged} unchanged. → {dst_dir}")


def main():
    print(f"Consolidating regression runs into: {TARGET_ROOT}")
    TARGET_ROOT.mkdir(parents=True, exist_ok=True)

    for env in ("qa1", "qa2", "prod"):
        print(f"\n[{env.upper()}]")
        consolidate_env(env)

    print(f"\nDone. Global regression folder: {TARGET_ROOT}")
    print("Sub-folders:")
    for sub in sorted(TARGET_ROOT.iterdir()):
        if sub.is_dir():
            png_count = sum(1 for _ in sub.rglob("*.png"))
            print(f"  {sub.name}/  ({png_count} screenshots)")


if __name__ == "__main__":
    main()
