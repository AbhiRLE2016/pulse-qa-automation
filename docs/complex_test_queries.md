# Intent API Test Queries — Complex Phrasing

**Purpose:** 100 hard test queries to probe the limits of the intent classifier on QA1.

**Target endpoints:**
- `POST /v2/intent` — production classifier
- `POST /intent/test` — raw LLM extractor + fuzzy match
- `POST /intent/chat-test` — chat-side step-1 classifier

**Focus:** comparison, ranking, vulnerability-filter combinations, multi-clause / conditional / hypothetical / cross-domain queries, and intentionally vague framings.

---

## A. Multi-clause comparisons with conditions (15)

1. Out of all AWS-hosted apps, which one has the worst critical-vulnerability backlog, and how does it compare to the OnPrem ones?
2. Among teams that completed at least 3 sprints, which one shows the steepest decline in velocity?
3. Looking at apps with above-average code coverage, which one still has the most open critical defects?
4. Which applications are simultaneously failing on both code quality and defect closure rates?
5. Considering only apps with active incidents this month, which has the worst mttr — and is it the same team with the most production defects?
6. Compare vulnerability remediation pace of bookfairs us against bookfairs ca over the last quarter and tell me which side AWS WorkSpaces are slowing down.
7. For classroom-magazines-adjacent teams, what's the trend in functional defects compared to sprint velocity?
8. If I exclude critical vulnerabilities older than 90 days, which app still has the worst security posture?
9. Which team has improved the most in code quality despite having the lowest test coverage?
10. Show me apps where defect closure has stagnated for 3+ sprints but critical vulnerabilities are also rising.
11. Among the top-5 most-deployed apps, which has the fewest production incidents per release?
12. Which team has consistently met SLA on mttr but missed it on uptime for at least 2 of the last 4 quarters?
13. Compare the share of critical vs high vulnerabilities for OnPrem-Linux vs AWS-Linux, and tell me which is improving faster.
14. Looking at apps with declining sprint velocity for 2+ sprints, which also has rising production defect counts?
15. Which app has both a degrading code-quality trend AND an aging critical-vulnerability backlog?

## B. Indirect / natural conversational phrasing (15)

16. What's the story with sfdc lately? Anything to be worried about?
17. Give me the breakdown of where we're bleeding the most on vulnerabilities.
18. Take me through how the bookfairs portfolio is doing this quarter.
19. If you had to pick one app that needs the most attention right now, which one and why?
20. Walk me through the worst-performing apps across all our metrics.
21. Help me prioritize — which teams should we focus on next quarter for improvement?
22. From a security perspective, what's keeping you up at night?
23. Tell me what's broken in the sprint cadence — anything looking off?
24. Anything weird showing up in classroom magazines this sprint?
25. How are we trending on the security score this month vs last?
26. Give me your honest assessment of cmdm's overall health.
27. If a leadership exec asked me which app is in the worst shape, what would I say?
28. Where are we exposed the most in terms of critical risk?
29. What are the silent failures we should be worried about?
30. Looking at everything, what would you escalate to the CIO this week?

## C. Conditional / hypothetical (10)

31. If we ignore vulnerabilities that have known mitigations, which app still has the most exposure?
32. Assuming we close every critical-aged-90+ vulnerability tomorrow, what would our security posture look like?
33. If we exclude AWS WorkSpaces from the workstation count, what does SentinelOne coverage look like?
34. What would the average mttr be if we exclude all P1 incidents?
35. If reading clubs online us and ca were merged, what would their combined sprint velocity be?
36. Assuming the same pace as last quarter, when will sfdc's critical-vulnerability backlog hit zero?
37. Pretending all Linux-OnPrem vulnerabilities were resolved, what's the next biggest risk?
38. If you removed the top-3 noisiest apps in OpsGenie, what would the average alert-fatigue percent be?
39. Suppose we doubled the sprint commitment for sfdc — what historical defect impact would that imply?
40. If stateprogram and state program were treated as the same app, what's their combined health?

## D. Time-relative + comparison combined (10)

41. Compared to last quarter, who's regressed the most in code quality?
42. Year-over-year, which app has the steepest decline in uptime?
43. Versus the 3-month rolling average, which team has the most anomalous mttr today?
44. Which team's defect count has grown fastest week-over-week?
45. Show me teams whose sprint velocity dropped >20% in the last 2 sprints vs the prior 4.
46. Compare current open critical-vulnerability count to 90 days ago across all apps.
47. Which app saw the biggest jump in production defects between Q1 and Q2?
48. What's the month-on-month delta in incidents for the top 3 customer-facing apps?
49. Which team has shown the most week-over-week improvement in alert noise?
50. Compare today's vulnerability backlog age distribution vs same time last quarter.

## E. Cross-domain (multi-tool in one question) (10)

51. Which app has the best balance of code quality, low defects, and minimal security exposure?
52. Find a team that's strong in sprint delivery but weak in production defect management.
53. Identify apps where SentinelOne coverage is high but Snyk vulnerabilities are also high.
54. Which apps are dragging down the org's overall quality score across SonarQube + Jira + Snyk combined?
55. Show apps with strong code quality (A rating) but weak operational health (high mttr, low uptime).
56. Teams with high test coverage AND fewer defects AND lower vulnerability counts — the "model citizens".
57. Apps with the best DORA-style profile (high deploy frequency, low MTTR, low change-failure rate).
58. Cross-reference vulnerability counts with team velocity — who has remediation capacity?
59. Which apps have both a code-quality issue and a SentinelOne agent-status issue?
60. Combine Wiz, Qualys, and Snyk — which app has the highest combined security debt?

## F. Vulnerability dashboard heavy filters (15)

61. Show me critical OS vulnerabilities on Linux Server hosted on AWS-Domestic aged 60-90 days.
62. Critical application vulnerabilities on Windows Server hosted OnPrem with no known fix.
63. High severity vulnerabilities on Linux Server hosted AWS-International aged 0-30 days.
64. Critical OS vulnerabilities older than 90 days excluding OnPrem.
65. Aging-bucket breakdown for critical vulnerabilities on Windows Workstation.
66. Hosted-location breakdown for high-severity application vulnerabilities.
67. Show vulnerability aging trend for OnPrem-Linux servers.
68. Critical+High vulnerabilities combined on AWS Linux servers.
69. Which platform has the most critical vulnerabilities aged 90+ days?
70. Compare critical OS vulnerabilities for Linux-OnPrem vs Windows-OnPrem aged 60+ days.
71. Which hosting environment has the worst vulnerability profile?
72. Show vulnerability count by source — Wiz vs Qualys VMDR vs Snyk.
73. Patchable vs unpatchable split for critical severity.
74. Top vulnerable packages across all apps from Snyk.
75. Apps where critical vulnerabilities outweigh high severity in count.

## G. Anaphoric / contextual (assumes prior conversation) (10)

76. Which apps did I just see? Give me their defect counts.
77. For those same apps, what's the sprint velocity?
78. Now compare them to the org average.
79. From this list, which one is improving and which is regressing?
80. Drill into the worst one and show me what's broken.
81. Which CVEs are driving these numbers?
82. Tell me who owns these applications.
83. Are any of these on the deprecated list?
84. Has anyone been alerted about these?
85. Show me the trend graph for that one.

## H. Multi-app implicit grouping (10)

86. How are the "reading clubs" applications doing?
87. Compare all "aem" applications.
88. What's the security posture across all customer-facing apps?
89. Look at all back-office services and tell me their health.
90. Compare scholastic-internal services vs customer-facing services.
91. Group apps by hosting environment and rank them by code quality.
92. What's the average health score for AWS-hosted services?
93. Tell me about the "bookfairs" portfolio overall.
94. How are all the "mq/messaging" related services doing?
95. Apps owned by the platform team — give me a summary.

## I. Vague / framing the classifier might struggle with (5)

96. Show me everything wrong with sfdc.
97. Tell me what's NOT working.
98. Anything I should know about?
99. Is everything okay?
100. Just give me the dashboard.

---
