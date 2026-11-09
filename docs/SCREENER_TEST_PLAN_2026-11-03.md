# Screener improvement plan
Date: November 9, 2026
Status: digest marked complete in the production screener. An offline CSV comparison tool for the next six financial fields is added. Direct API source testing remains open.

## Goal

Make the main screener comparable to Finviz in values and layout. Small documented gaps and minor differences are acceptable. Keep four weekly news/digest groups and five year ranges. Keep accepted fields stable, including 50 Day High.

This plan supersedes the earlier digest comparison as the next testing task. Do not use the field lab to retest digest.

## 1. Use the existing reference

Use 1030smuni.csv, supplied for October 30 after close, and saved run 41422503234. A new Finviz export is useful for a later fresh comparison but is not required to start planning or test saved news.

Match the reference date and session for technical calculations. Separate differences caused by a newer quote, estimate or fiscal period from formula errors. Our custom weekly digests and five year ranges need their own checks; Finviz lifetime ranges are not equivalent.

## 2. Complete one source directory

Extend the source ledger in docs/SCREENER_CHANGE_REGISTER_2026-11-02.md. Include APIs, websites and sources previously tested, requested or configured.

For each source list:
1. Supported fields and whether the connected route can search, read URLs, return structured data or summarize supplied text.
2. Account tier, requests/tokens per minute, day or month, resets, shared restrictions and verified date.
3. Working status, strengths, weaknesses, existing evidence and setup still needed.
4. Actual usage and local caps separately from account allowance. Unknown remains UNKNOWN.

Mike reports NVIDIA resets every minute. Verify the account/model allowance and any other quotas before the test. A text model receiving a URL does not prove browsing. A missing published cap does not prove unrestricted access.

Give every suitable source with verified minute only or unrestricted free allowance an opportunity on the selected fields. Compare overall quality and unique gap fills. Continue comparing after a source fills most rows. Use lower allowance sources where they add useful coverage, especially difficult blanks. Pace requests across resets and retain quota ledgers. No paid API or GPT API.

## 3. Retarget the existing test screener

Use ten fixed tickers from the October 30 Finviz file, weighted toward the six fields' blanks and largest mismatches. Keep the same tickers and cutoff for every source. Do not test digest in this field lab.

The older model field lab is digest only and is not used for this batch. The financial CSV comparator uses the same ten tickers and Finviz reference for candidate source files. Its initial six-field batch has now been narrowed to two remaining investigations. It makes no API calls. Add bounded API adapters that export candidate CSVs before live source testing. Reuse saved API receipts first; save per field values, sources, dates, missing counts and quota use.

## 4. Digest is complete in the screener

The production digest stack was added on November 8, commit 8badc8e. It is checked off as integrated. Do not include digest in the next field lab. Live provider and factual quality review remain separate follow up work and do not reopen digest development unless a concrete defect appears.

## 5. Remaining field work

The original six-field queue was too broad. It carried forward older flags before the matched comparison was reviewed. Based on the saved October 30 comparison, four fields are accepted for now and are removed from the fix queue:

- Revenue Surprise
- EPS Next Q
- EPS Surprise
- Analyst Recom

Focus remaining work on:

1. **EPS Growth This Year:** compare the estimate period/definition and resolve the large mismatches.
2. **EPS Growth Quarter:** investigate only the known large outlier from the 100 ticker run; the ten ticker sample matched 7/7 paired values.

Use saved provider receipts before making new calls. Keep the October 30 cutoff, and record field level sources and fiscal periods. Do not spend calls rechecking accepted close matches without a specific ticker-level question.

Show attempted and filled counts, values side by side with Finviz, missing cases, average and worst difference, and distinct gap fills per source. Keep percentages in percentage points and EPS estimates in dollars. Retain usable existing values unless evidence supports a correction. The test alone does not change production; queue only proven fixes for the next real screener update.

## Current status

Digest integration is complete in the production caller. The new offline six field comparator is at scripts/compare_financial_fields.py with a pinned ten ticker input. The saved baseline comparison used zero API calls. Next add bounded extraction for TradingView, Yahoo, Finnhub and Alpha Vantage as needed; do not launch the digest lab for this batch.
