# Complementary source review — 2026-10-17

UTC start: 2026-10-17T07:34:32.978Z; UTC end: 2026-10-17T07:36:34.806Z.  
Repository: thedukeryan/AI-Screener-; base `5b24c6412b824b437bd95c11eac4ed1412ac547f`.

Source selection for this ChatGPT conversation only. No code, repository writes, workflow launches, paid signup, API integration, Bigdata, or TipRanks content calls. The [previous review](https://github.com/thedukeryan/AI-Screener-/blob/5b24c6412b824b437bd95c11eac4ed1412ac547f/docs/diagnostics/SOURCE_SUPPLEMENT_REVIEW_2026-10-16.md) was read successfully at the corrected base. No matched20 content pilot or universal coverage ranking was attempted.

## Recommended source policy

First pass: use broad web to locate verified issuer IR/newsroom/event pages and SEC filings/exhibits. Verify company/security, original publication date and factual event. Primary issuer-attributed newswire releases can corroborate when original publisher and dateline are verified; newswire access/retention terms were not newly reviewed here.

Second pass: Yahoo Finance, MarketBeat and Simply Wall St may suggest original-source URLs for unresolved rows. These are discovery routes, not approved secondary data imports or a licensed evaluation corpus. Return to original primary evidence before retaining facts. Zacks website automation is excluded; the installed plugin remains an ephemeral candidate route under prior conclusions. The Fly retains its prior candidate-only status. TipRanks content and Bigdata remain excluded.

## Source matrix

| Route | Role / useful event coverage | Verification and noise controls | Access / minimal-fact archive confidence |
|---|---|---|---|
| Issuer IR, event calendars, and press releases | Best evidence of issuer announcements; cannot cover all independent reporting. Confirm explicitly announced fiscal period/date. An IR calendar entry is sufficient for date, not unstated release time. | Company legal name plus ticker/exchange, or verified company-to-IR link; avoid ticker-only name matching. Original dateline/publication timestamp; evergreen calendar observation date cannot establish announcement date. | Medium-to-high for a self-authored minimal factual record plus original URL; site-specific restrictions still apply; no blanket license for copied releases. Public pages vary by host and may block tools; no subscription assumed. |
| SEC EDGAR | Material filing-backed events; 8-K/6-K with exhibits are complementary to IR. Filing date and event date are distinct. Can confirm announced release date if actually stated in a filing/exhibit; do not project from filing cadence. | CIK plus conformed legal name/ticker mapping; fund identity must remain distinct. Accession acceptance timestamp, filing date, and exhibit dateline separately. | High: SEC official FAQ explicitly states government-created content and EDGAR public filing content are free to access and reuse; avoid implying other linked content is licensed. Published maximum 10 requests/second across automated access. Respect identification/fair access; current task uses ChatGPT web tools, not a new integration. |
| Google/Bing-style broad web discovery through this conversation's search tool | Best connective route from full company name + ticker to original publisher; use date/issuer/domain-focused queries. Locate original company calendar or date announcement. | Match legal name and security; acronyms alone invite collisions. Search crawl/relative date is not original publication evidence; open original source. | Store selected original-source URLs and independently verified facts. Do not archive snippets or use search as a workaround for publisher restrictions. Search engines backing this tool were not identified as Google/Bing; do not claim direct Google/Bing API access or quotas. |
| Yahoo Finance syndicated news | Useful syndication locator; provider/dateline/source link identifies whether release, commentary, or replay. A Yahoo copy is not independent corroboration of the same wire release. Follow original company/wire announcement; quote calendar alone does not establish confirmation. | Require named company plus ticker in source body/dateline; do not rely on sidebar ticker tags. Retain original release dateline, source provider and first publication; distinguish Yahoo update time. | Low/unestablished for website extraction and durable derived dataset. Official indexed Yahoo terms restrict automated collection without prior permission; primary open errored. Save original verified facts under primary URLs instead. No documented licensed endpoint or published ChatGPT-specific quota verified; do not create a scraper. |
| Zacks website and installed Zacks news plugin | Plugin metadata offers recent news for one or more tickers; prior review found sparse news and analyst commentary, not general event coverage. No new proof that the installed news route supplies confirmed future earnings dates. | Explicit ticker-filtered plugin calls help, but source content must still match company and event. Published article date must be distinguished from the quarter/event discussed; commentary can revisit old results. | Website terms expressly prohibit automated extraction and restrict reproduction. Connector availability is not durable archive/model-evaluation permission; raw plugin outputs remain unapproved. New website terms open hit bot interstitial. No financial plugin call made; no published connector rate/credit limit established. |
| MarketBeat profile/news/earnings pages | Can expose otherwise missed event URLs, but pages mix articles, syndicated links and advertisements; linked TipRanks content stays excluded. Candidate calendar only unless independently issuer-confirmed. Estimated/scheduled wording can differ by page/render. | Profile legal name, NYSE/Nasdaq ticker and business description help disambiguate. Verify original publisher; a listing date or page crawl is not event publication time. | Unestablished for trial corpus from MarketBeat content. Official terms reserve rights, restrict copying/derivatives and commercial reproduction, and prohibit bulk redistribution; private GitHub does not settle permission. Public profile/earnings pages accessible in this check. Official FAQ says free calendars/profile access; All Access earnings screener is paid. No ChatGPT plugin or quota verified. |
| Simply Wall St stock timelines and news | Timeline can reveal CFO/dividend/result candidates; analysis articles often combine past events, valuation and community views rather than a new event. Use date announcement as a lead; source back to issuer before confirming. | Exchange/ticker encoded in canonical company URL helps, but original named issuer still required. Article publication date, timeline date and underlying event/effective date differ; do not count reanalysis as a newly announced event. | Low/unestablished for dataset retention. Official S&P conditions retain proprietary rights and prohibit furnishing data for reuse/retransmission without prior written approval. No permission inferred from public visibility. Search-indexed material available. Official terms returned extensive promotions plus S&P conditions; no published connector quota verified. |

## Matched20 protocol

1. Give every arm the same rows, historical cutoff, source policy and budget. Legal issuer/security matching precedes acceptance.
2. News window is October 12, 2026 00:00:00 ET through October 15, 2026 23:59:59 ET. Retrieval is October 17. Later-published information cannot fill this snapshot even when describing an earlier event.
3. An original publisher date without a clock is valid with `publication_precision=date`. Never fabricate clock/timezone. Score exact timestamp and date-only candidates separately.
4. Confirm Earnings Date only from an explicit issuer/filing announcement identifying fiscal period and date. Historical confirmation requires publication by cutoff. An undated current calendar does not establish when the entry became known.
5. NAN and NZF stay in the sample; quarterly corporate earnings are `not_applicable_closed_end_fund`. Fund distributions and other news may still qualify.
6. Keep `found_verified`, `found_unverified`, `checked_empty`, `partial`, `source_error` and N/A distinct. No item on a checked issuer page does not mean no news exists.
7. Deduplicate syndicated copies of the same event. Treat valuation recaps, recurring stock-screen stories and promotional blocks as commentary/noise unless a dated material event independently qualifies.

Root's per-arm ceiling is 20 news queries + 20 opens, 6 Earnings Date queries + 6 opens, 52 actions and 12 minutes. This source review used a separate budget.

Retain only compact self-authored facts and provenance: ticker, legal company, security type, event type, factual summary, event date, original publication date/timestamp and precision, original URL, source type, checked-at UTC, historical eligibility, verification status and reason. Earnings additionally needs fiscal period, confirmed date, confirmation state and confirmation publication date; unstated time/session/timezone remain null. Private GitHub storage alone does not establish retention rights. Do not save restricted secondary raw output, titles or story IDs as evaluation material.

## Bounded observations

A directly opened [Gorman-Rupp issuer calendar](https://www.gormanrupp.com/en/investor_information) currently lists an October 23, 2026 Q3 earnings release, with no time or announcement publication timestamp. The [MarketBeat page](https://www.marketbeat.com/earnings/reports/2026-10-23-the-gorman-rupp-company-stock/) used scheduled wording when opened, while indexed text used estimated wording. This illustrates confirmation-state handling, not a solved matched20 row or proof the announcement existed before October 15.

Indexed Yahoo releases showed BUSINESS WIRE attribution, issuer name/ticker, dateline and original source links. Simply Wall St results mixed prior earnings, CFO-transition and valuation commentary. MarketBeat mixed company headlines and unrelated promotional advertising. These observations support original-source tracing and event deduplication; they do not measure source recall.

## Official access evidence

- [SEC reuse FAQ](https://www.sec.gov/files/about/webmaster-faq.htm) was directly opened; [EDGAR access guidance](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) provided published 10-requests/sec fair-access guidance.
- [Yahoo terms](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html?ncid=mbr_idnedulnk00000001) were obtained as official indexed text; full page open errored.
- [Zacks terms](https://www.zacks.com/terms_of_service) were obtained as official indexed text; open hit a bot interstitial.
- [MarketBeat terms](https://www.marketbeat.com/terms/) were directly opened. Its [FAQ](https://www.marketbeat.com/faq/) describes free calendars/profile access; its [earnings screener](https://www.marketbeat.com/all-access/earnings-screener/) is identified as All Access.
- [Simply Wall St terms](https://simplywall.st/terms-and-conditions) were directly opened, including S&P proprietary rights/reuse conditions.

These are operational source/retention judgments, not comprehensive legal clearance. No connector allowance, unpublished quota, credit balance or archive license was inferred.

## Calls and limitations

12 search queries in 4 search-tool calls; 8 page opens including one link click; 2 find operations; 0 financial-plugin content calls. Two GitHub read calls: first failed due malformed supplied ref, second succeeded after correction. Seven source routes were assessed.

The initial search batch was irrelevant; subsequent targeted queries were useful. No matched20 content pilot was performed. Yahoo/Zacks policy evidence is indexed, not a successful full-page terms read. Issuer terms were not exhaustively reviewed. Current undated calendars cannot prove historical knowledge. No new newswire, Fly, Zacks-connector or secondary-provider archival license was established. No model/API price research was performed.

Machine-readable source matrix, evidence URLs, allowed discovery/fact domains, record schema and policy are in source_review.json.
