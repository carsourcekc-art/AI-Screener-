# Screener improvement plan
Date: November 3, 2026
Status: framework build and one ten ticker digest comparison explicitly authorized November 3, 2026

## Goal

Make the main screener comparable to Finviz in values and layout. Small documented gaps and minor differences are acceptable. Keep four weekly news/digest groups and five year ranges. Keep accepted fields stable, including 50 Day High.

This plan supersedes the earlier five ticker start, financial first test order and suggestion to begin another full 100 ticker run.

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

## 3. Build one reusable testing tool after confirmation

Start with ten tickers. Save the list and keep identical tickers, evidence and cutoff for all sources in a comparison. Choose cases with saved news plus previously missing or incorrect fields.

One settings file selects tickers, fields, sources and spending limits. Reuse production collector functions where practical. Save each source response so later field comparisons can reuse it. New sources use the same result format.

Reuse the ticker list across fields. Target its failed cases. If a later field has no difficult cases in this list, document the need to add or replace cases rather than silently changing the comparison or retesting solved cases.

## 4. First comparison: digest

Use the ten tickers and saved news titles, URLs and available article text. Retrieve any needed article content once, then reuse it across providers. Check issuer and publication date before accepting it as evidence. Compare saved headlines and dates against Finviz where available.

Candidates include NVIDIA, Groq and Gemini, subject to confirmed free allowance and route suitability. Include other suitable available providers in the planned comparison. Keep Groq autonomous browser search disabled.

Give every provider the same evidence and brief output requirements. Where supported, request all populated weekly buckets together per ticker, with each digest limited to its own dated articles. Skip empty evidence buckets.

Plan one comparison on ten tickers. Save successful outputs and resume only unfinished cases. Repeat a case only for a named repair or unanswered question. On quota exhaustion, preserve results and continue with other allowed providers.

Compare factual support, correct issuer/week, usable output count, readability, errors, speed and actual credits/tokens. Record both a strong primary route and useful backups. Counted summaries alone do not establish quality.

## 5. Next fields: choose previous failures

Proposed order after digest:
1. Earnings and estimates: Revenue Surprise, EPS Next Q, EPS Surprise, Analyst Recom and EPS Growth This Year.
2. Earnings Date and quarterly EPS/sales growth.
3. Float, ownership, transactions and short interest.
4. Ratios and margins.
5. Technical outliers, trades and after hours volume.
6. Structured dilution/ATM and market report coverage.

Test one or two related fields at a time. If one request supplies several relevant fields, preserve all of them together. Group proven updates into batches of up to five fields.

For remaining blanks, try previously useful websites for that exact field. Use an available page retrieval tool to supply actual page content to NVIDIA or another suitable model. Record the page URL, source date, fiscal period, units and value. Unsupported guesses remain blank.

Show coverage on attempted difficult cases, correct values, remaining blanks and unique gaps filled by each source. Show median and worst differences. For percent valued fields, show both values and the gap in percentage points. A ten ticker result describes that sample, not the full market.

## 6. Save results and add solutions to the main screener

Append date, test ID, ticker, field, source, method, limits, usage, attempted/returned/accepted value, failures and next action to the existing register. Preserve failed attempts.

Use these stages: Open; Isolated test; Resolved for integration; Added to screener; Confirmed working. Save integration date, commit and actual production caller. Only mark completed after integration into the actual screener; record working output validation separately. Tests alone never complete a screener change.

Check integration with saved inputs where possible. Use the next explicitly authorized real screener run to confirm accumulated updates together. Avoid repeating source comparisons to check formatting or wiring. Hold a larger run until enough updates are integrated and Mike confirms it.

## 7. Keep work small

Use Luna for routine build work and documentation when available. Reserve Sol for difficult code and a short review where needed. Report the model actually used.

Reuse data, batch compatible calls and record useful fills as well as usage. Keep schedules off. Confirm large tasks before starting. Provide the actual run link after an authorized launch; monitor only for confirmation or a specific active test problem, then wait for Mike.

## Current status

The user explicitly authorized the framework build and one ten ticker digest comparison on November 3. Luna agents built core/provider modules and the source directory; Sol inspects the final code before launch. See docs/FIELD_LAB_README.md and outputs/field_test_requests for the exact authorized settings and status. No production digest source is promoted by this comparison.
