"""
Rank QA2 vs PROD regression screenshot pairs by how different they look.
Higher score = more visual divergence = more likely to have count mismatches.

Uses pixel-level diff on the right-side dashboard region (where headline
numbers live).

Output: sorted ranking + an Excel file for review.
"""
import sys
from pathlib import Path

import pandas as pd
from PIL import Image
import numpy as np

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent
RUN_DATE = sys.argv[1] if len(sys.argv) > 1 else "08-05-2026"

QA2_PROGRESS = BASE / "qa2_regression" / "runs" / RUN_DATE / "_progress.xlsx"
PROD_PROGRESS = BASE / "prod_regression" / "runs" / RUN_DATE / "_progress.xlsx"
QA2_DIR = BASE / "qa2_regression" / "runs" / RUN_DATE
PROD_DIR = BASE / "prod_regression" / "runs" / RUN_DATE

OUT = BASE / "regression" / "runs" / RUN_DATE / "comparison" / "screenshot_diff_ranking.xlsx"


def first_screenshot(env_dir: Path, app: str, bucket: str, files_field):
    if pd.isna(files_field):
        return None
    parts = [p.strip() for p in str(files_field).split(",") if p.strip()]
    # Prefer the initial top viewport
    for p in parts:
        if "_part1_top_" in p:
            full = env_dir / app / bucket / p
            if full.exists():
                return full
    if parts:
        full = env_dir / app / bucket / parts[0]
        if full.exists():
            return full
    return None


def diff_score(qa2_img: Path, prod_img: Path) -> dict:
    """Return diff metrics. Crop right ~55% of image (the dashboard side)."""
    try:
        a = Image.open(qa2_img).convert("RGB")
        b = Image.open(prod_img).convert("RGB")
    except Exception as e:
        return {"err": str(e)}

    # Resize both to same size (use the smaller of the two)
    w = min(a.width, b.width)
    h = min(a.height, b.height)
    a = a.resize((w, h))
    b = b.resize((w, h))

    arr_a = np.asarray(a, dtype=np.int16)
    arr_b = np.asarray(b, dtype=np.int16)

    # Right-side dashboard region (x: 45%–100%, y: 0–100%)
    x_start = int(w * 0.45)
    right_a = arr_a[:, x_start:, :]
    right_b = arr_b[:, x_start:, :]
    right_diff = np.mean(np.abs(right_a - right_b))

    # Top-right "headline number" region (x: 65%–95%, y: 0%–20%)
    x_h_start = int(w * 0.65)
    x_h_end = int(w * 0.95)
    y_h_end = int(h * 0.20)
    head_a = arr_a[:y_h_end, x_h_start:x_h_end, :]
    head_b = arr_b[:y_h_end, x_h_start:x_h_end, :]
    head_diff = np.mean(np.abs(head_a - head_b))

    # Full-image overall diff for context
    overall = np.mean(np.abs(arr_a - arr_b))

    return {
        "overall_diff": float(overall),
        "right_panel_diff": float(right_diff),
        "headline_diff": float(head_diff),
    }


def main():
    qa2 = pd.read_excel(QA2_PROGRESS, sheet_name="Progress")
    prod = pd.read_excel(PROD_PROGRESS, sheet_name="Progress")
    qa2_idx = {(str(r["App"]), str(r["Query"])): r for _, r in qa2.iterrows()}
    prod_idx = {(str(r["App"]), str(r["Query"])): r for _, r in prod.iterrows()}
    shared = sorted(set(qa2_idx.keys()) & set(prod_idx.keys()))
    print(f"Shared queries: {len(shared)}")

    rows = []
    for i, (app, query) in enumerate(shared, 1):
        q = qa2_idx[(app, query)]
        p = prod_idx[(app, query)]
        bucket = str(q.get("Bucket"))
        qa2_p = first_screenshot(QA2_DIR, app, bucket, q.get("Files"))
        prod_p = first_screenshot(PROD_DIR, app, bucket, p.get("Files"))
        if not qa2_p or not prod_p:
            continue
        d = diff_score(qa2_p, prod_p)
        if "err" in d:
            print(f"  ERR {app} | {query}: {d['err']}")
            continue
        rows.append({
            "App": app,
            "Bucket": bucket,
            "Query": query,
            "QA2 Status": str(q.get("Status")),
            "PROD Status": str(p.get("Status")),
            "headline_diff": round(d["headline_diff"], 2),
            "right_panel_diff": round(d["right_panel_diff"], 2),
            "overall_diff": round(d["overall_diff"], 2),
            "QA2 File": str(qa2_p.relative_to(BASE)),
            "PROD File": str(prod_p.relative_to(BASE)),
        })
        if i % 25 == 0:
            print(f"  scored {i}/{len(shared)}")

    df = pd.DataFrame(rows)
    df = df.sort_values("headline_diff", ascending=False).reset_index(drop=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(str(OUT), index=False)
    print(f"\nWrote ranking → {OUT}")
    print(f"Total scored: {len(df)}")
    print()
    print("Top 25 by headline-region pixel diff (probable count mismatches):")
    cols = ["App", "Bucket", "Query", "headline_diff", "right_panel_diff"]
    print(df.head(25)[cols].to_string(index=False))


if __name__ == "__main__":
    main()
