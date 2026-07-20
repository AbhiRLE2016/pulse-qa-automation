# Screenshot Capture Rules

## Goal
For every query, capture **enough screenshots** that a human reviewer can verify the AI insights and the right-side visualization without having to re-run the query.

## Rules

### S1. Always capture before audit
Screenshots are taken **after** the loading indicators clear and **before** the contradiction-matrix audit runs. If the audit fails or is wrong, the screenshots are still the source of truth.

### S2. Initial viewport first
The first screenshot (`part1`) is always the unscrolled viewport with both panels at scrollTop = 0:
```js
window.scrollTo(0, 0);
document.querySelectorAll('*').forEach(el => { el.scrollTop = 0; });
```

### S3. Auto-detect every scrollable panel
After the initial shot:
- Find every `div / section / main / aside` with `overflowY: auto/scroll/overlay` AND `scrollHeight > clientHeight + 50` AND `clientHeight >= 100` AND visible.
- Tag each by side (LEFT or RIGHT) based on whether its center is left or right of `window.innerWidth / 2`.
- Deduplicate **nested** scrollers within the same side — the inner one wins, the outer wrapper is dropped.

### S4. One viewport per scroll step
For each detected scroller:
- `remaining = scrollHeight - clientHeight`
- `step_size = clientHeight` (one viewport at a time)
- `steps = ceil(remaining / step_size)` (at least 1)

Reset all panels to top before scrolling each one (so a long-left scroll doesn't leave the right panel mid-scroll). Wait 500ms between scroll steps for animations to settle.

### S5. Naming
- `query_{ID}_part{N}_{YYYYMMDD_HHMMSS}.png`
- `part1` is always the initial viewport.
- `part2`+ are scroll steps in the order panels were detected.

### S6. Bucket folders, not flat
Save under `evidence/{env}/{DD-MM-YYYY}/{Bucket}/`, not flat under `evidence/{env}/{DD-MM-YYYY}/`. The bucket folder makes it easy to scan by tool.

### S7. Wipe stale screenshots on re-run
When `rerun_failed_queries.py` re-runs a query, it deletes the prior `query_{ID}_part*.png` files for that query before capturing new ones. Otherwise the report would reference both old and new shots.

### S8. Resolution
Viewport: `1920 × 1080`. Don't change this — the auto-scroll math depends on it, and reviewers expect a consistent shape.

### S9. Multi-screenshot scrolling per query — not just the viewport
The single most common failure mode is "the validator only captured the initial viewport, but the AI insights extend below the fold and the screenshot doesn't show them." Always go through every scroll panel; never short-circuit on `part1`.

### S10. Scroll cleanup after capture
After all screenshots:
```js
window.scrollTo(0, 0);
document.querySelectorAll('[data-scroll-id]').forEach(el => {
    el.scrollTop = 0;
    el.removeAttribute('data-scroll-id');
});
```
This ensures the next query starts from a clean state.
