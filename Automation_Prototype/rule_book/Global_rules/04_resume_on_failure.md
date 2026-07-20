# Resume on Failure — Never Delete, Always Patch

## Core principle
A run that crashes mid-way leaves valid screenshots and partial reports. **Those are not garbage** — they are evidence for the queries that did succeed. Resume from the partial state; never wipe the run folder.

## Recovery options (cheapest first)

### Level 1 — Just relaunch
If a smoke run dies (browser crash, network blip), simply rerun:
```
python validator_env.py qa2
```
The validator will skip queries it has already captured and pick up from where it stopped. No flags needed.

### Level 2 — Re-run specific failed queries
If a few specific queries timed out / hit client errors / showed "still loading" body content:
```
python rerun_failed_queries.py qa2 5 15 21
```
- Backs up the existing `Validation_Report.xlsx` to `Validation_Report.xlsx.bak`.
- Wipes the stale screenshots for those query IDs only.
- Captures fresh screenshots.
- Patches just those rows in the Excel; preserves all other rows.
- Regenerates the HTML report.

### Level 3 — Full re-run from scratch
Only if the entire run is suspect (e.g., wrong env URL, wrong creds). Move the existing folder aside first:
```
mv smoke_test/runs/06-05-2026 smoke_test/runs/06-05-2026.bad
python validator_env.py qa2
```
**Don't delete** — move. The bad folder may still help debug what went wrong.

## Detection — which queries need re-running?

Use `PYTHONIOENCODING=utf-8` so emoji-laden bodies don't crash the diagnostic.

### Indicators of a stuck query
1. **Loading phrases at the start of the body:**
   - `Analyzing results…`
   - `Fetching data…`
   - `Determining what data to fetch…`
   - `Understanding your question…`
2. **Body text length < 200 chars** (and not the intentional dashboard placeholder).
3. **Right-panel metrics empty (< 50 chars)** when the matching env has substantial metrics — usually means the right side never rendered.
4. **Visually:** open `query_{ID}_part1_*.png` — if the left panel shows a spinner / "Analyzing…" badge, it's stuck.

### Indicators that look like failures but aren't
- Dashboard placeholder (`📊 Your … dashboard visualization is loading on the right panel`) — intentional.
- RBAC denial (`I'm sorry, but your current role does not have access`) — intentional.
- "Not Configured" responses — intentional.

## Backups
`rerun_failed_queries.py` always creates `Validation_Report.xlsx.bak` before patching. If something goes sideways, restore from the backup.

## Logs
Every run writes `run_<env>_<ts>.log` (via `tee`) and the underlying background task captures stdout. If the live log file is empty, check the harness task output file at `C:\Users\<user>\AppData\Local\Temp\claude\…\tasks\<task_id>.output`.
