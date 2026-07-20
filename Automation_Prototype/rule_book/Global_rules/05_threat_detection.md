# Threat Detection — Advisory Flag, Not a Verdict

## What it is
A boolean flag (`Has Threat`) on each query row. It triggers a **red highlight** in the HTML report and shows up in the cross-env comparison as a `Threat keywords` diff.

## How it's detected
After the AI summary and metric-card text are captured, the validator runs:
```python
combined_text_lower = (summary_text + " " + metrics_text).lower()
row["Has Threat"] = any(kw in combined_text_lower for kw in THREAT_KEYWORDS)
```

## The keyword list
```
threat, infection, infected, malware, blocked, block,
ransomware, trojan, exploit, compromised, quarantine,
attack, breach, intrusion, phishing
```

## Why this is advisory only
- These words **legitimately appear** in security-tool responses (Umbrella DNS, SentinelOne EDR, Snyk vulnerabilities). A SentinelOne dashboard mentioning "blocked threats: 12" is normal output, not a real-time security incident.
- They also appear in **non-security contexts** (Datadog: "request blocked by rate limiter", Statuspage: "incident: site blocked"). False positive ground.

## How to interpret
- **Threat = True on both QA2 and PROD** → expected for security-tool queries; nothing to flag.
- **Threat = True on PROD only, False on QA2** → check whether the difference is a real anomaly (e.g., PROD detected a malware incident QA2 didn't) or just wording variance. Open both screenshots.
- **Threat = True on QA2 only** → similarly verify; QA1/QA2 sometimes have different test fixtures that include threat-named test data.
- If the only auto-detected diff for a query is `Threat keywords mismatch` and reading both responses shows the same intent, **add a manual override** in `compare_qa2_prod.py`.

## Known false-positive triggers (verified across our runs)
- `Latency times for myscholastic` — PROD response includes the word `block` in a DNS/network context.
- `Compare sprint data for cmdm, nwri and core services` — PROD's sprint analysis mentions a `blocked` story, not an actual threat.

These are already in the override list.
