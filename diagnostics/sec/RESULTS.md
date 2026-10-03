# Bounded SEC follow-up — 2026-10-03
Production commit: 5d33ae334dfe007aeb017d0ebeed32d4499fa3aa
Verified GitHub check: https://github.com/thedukeryan/AI-Screener-/actions/runs/37107169701
Artifact: sec-financial-check (11267978621), report.json and raw WTTR companyfacts response.
Only production changes: real SEC identity in collector; SEC_CONTACT_EMAIL supplied by daily workflow. [skip ci] avoids an unnecessary full screener; scheduled runs use the new identity.
No financial or ownership values were replaced.

Saved 2026-09-30 benchmark comparisons:
- WTTR Quick Ratio: SEC 1.404399819 vs Finviz 1.40 (0.314% difference).
- CRCT Quick Ratio: SEC 1.934630927 vs Finviz 1.96 (1.294% difference).
- SAIC: reject Quick Ratio because latest inventory is from 2024 while current assets/liabilities are from 2026. Never assume missing inventory is zero.
- WTTR standard companyfacts shares are stale; require filing-instance share-class extraction.
- CRCT companyfacts total common shares = 209,369,360; this is not the listed-Class-A denominator for Float %.
- Earlier saved cover-page tests, recalculated at Sep30 benchmark prices: WTTR $2,551,779,833 vs Finviz $2,551,780,000; CRCT $1,336,255,374 vs Finviz $1,336,260,000. Issuer-specific economic class definitions differ; no ticker-specific regex promoted.

Controls passed: missing facts, future filing rejection, mismatched financial periods, share freshness candidate guard, production identity defaults/environment overrides, syntax.
One live WTTR request used the actual collector identity expression: HTTP200 and same dated Quick Ratio.
First CI attempt failed due a truncated uploaded fixture; corrected fixture parsed locally and final CI passed.

Next: expand Quick Ratio comparison using saved SEC payloads; implement generic filing-instance class parsing before changing shares/market cap/Float %. The three-ticker test does not prove universe-wide reliability.
