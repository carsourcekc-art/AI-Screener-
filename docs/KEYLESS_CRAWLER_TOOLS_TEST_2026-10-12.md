# Keyless extraction tools — live test October 12, 2026

Actual publisher download/extraction was attempted. This measures extraction after an article URL is known; it does not measure company news discovery, 30-company coverage, or daily-run reliability.

Frozen acceptance window: October 8, 2026 at 23:54:12.944591 UTC through October 12 at the same time. Tests crossed midnight UTC; they remain the October 12 Chicago work session.

| Tool | Actual result | Value for final screener |
|---|---|---|
| newspaper3k 0.2.8 | Download and parse succeeded on all three selected publisher pages; readable article bodies of 3,667–4,978 characters | Worth a bounded fallback for optional article summaries after headline, publisher URL, issuer and date validation. It is not a news discovery source. |
| Crawl4AI 0.9.4, browser mode | Python API attempted, but browser absent. One 17.7-second Chromium installation attempt failed with invalid/truncated ZIP downloads | Browser extraction NOT RUN because setup failed in this environment. Do not label library broken; GitHub runner/browser installation requires separate test. |
| Crawl4AI 0.9.4, built-in HTTP strategy | Initial attempt failed because aiohttp did not inherit the environment proxy. Passing the normal environment proxy succeeded on fresh JOE and stale VIR, returning approximately 14,000 markdown characters each | Working alternative without Chromium or a vendor key. Default output includes navigation; cleaner body extraction and dependency/runtime costs must be compared before enabling. |
| newspaper4k | Not installed or tested; newspaper3k already installed and executed successfully | Keep as separate, maintained compatibility candidate if later faults justify it. Do not count as tested. |

## Original publication verification

| Page | newspaper3k built-in publish date | Original publisher JSON-LD datePublished | Window decision |
|---|---|---|---|
| JOE, Business Wire release | Missing | 2026-10-12T21:00:00+00:00 | Accept date; fresh |
| NGVT, Simply Wall St article | Missing | 2026-10-09T05:37:51.931Z | Accept date; fresh |
| VIR, Stocktwits article | Missing | 2026-02-24T01:58:13Z | Reject; stale |

Crawl4AI HTTP recovered the same original publication values for JOE and VIR. The previously observed March 5 Stocktwits displayed date is not the original JSON-LD publication timestamp. Both dates are stale, so neither rescues the story into the four-day window. Never substitute search discovery date or last update time.

All original URLs, HTTP outcomes, excerpts, publication provenance, errors, dependency versions and elapsed times are saved in `docs/evidence/keyless_crawler_tools_test_2026-10-12.json`.

## Safeguards and reproducibility

`diagnostics/crawler_tools_keyless_test.py` contains the actual Python API calls. Each network/tool worker runs in its own process group and has a 15-second hard wall limit; timeout kills the whole group. The test saves after each result. Browser repair has a 60-second wall limit and is attempted only once. The article stage has a 240-second budget. Package installation completed in 49.4 seconds under a 90-second deadline, in an isolated scratch target, including `lxml_html_clean` compatibility dependency.

The first run also recorded failed browser starts and failed direct HTTP attempts; successful environment-proxy follow-ups remain separately visible. Environment-proxy configuration uses the execution environment's existing connection, without rotation or bypass. No keys, sign-in, model calls, paid services or production changes were used.

To reproduce, install the recorded dependencies into an isolated environment, then run the diagnostic with `--deps` pointing to that environment's package directory. The script's default path identifies this session's scratch installation; setup must be repeated on another machine. Its selected pages are three known examples, including one deliberate stale control. They cannot establish market-wide coverage.

Recommendation: retain publisher metadata verification independently of body extractors. Add a body extractor only after discovery has found a relevant, fresh story, and only for stocks needing a brief summary. Use a hard wall timeout and preserve title/URL even if full-text extraction fails. Compare newspaper3k cleaner body output against the existing lightweight extraction before making a production dependency choice. Crawl4AI remains a working HTTP candidate and an untested browser candidate, rather than a rejected library.
