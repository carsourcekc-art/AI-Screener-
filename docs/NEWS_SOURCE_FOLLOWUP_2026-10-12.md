# News source follow-up and corrected links — October12,2026

The earlier review had real documentation searches and bounded live tests, but was not an exhaustive live test of every suggestion. The complete source registry records reviewed, tested and unresolved separately: [NEWS_SOURCE_SHORTLIST_2026-10-12.md](NEWS_SOURCE_SHORTLIST_2026-10-12.md).

- GNews API: https://gnews.io/pricing ; https://docs.gnews.io/ .100 free requests/day,up to10 articles/request,12-hour delay,30-day history; noncommercial projects explicitly permitted. This is an option for Mike's personal screener; it was not live-tested because no key was supplied.100×10 is an allowance up to1000 returned article records, not guaranteed distinct stories or coverage of300 issuers. Boolean/date search is documented; batching still needs matched per-company results and pagination checks.
- GNews Python wrapper: https://github.com/ranahaani/GNews . Separate keyless Google RSS library; no same100-request entitlement implied.
- Open News identified: https://github.com/alphap365/open-news ; https://pypi.org/project/open-news-api/ . Documents news search, publisher attribution, extraction and source discovery. This had been prematurely left ambiguous. Now documentation-reviewed, not live-tested; prioritize bounded keyless link/date validation trial.
- Reddit thread traced: https://www.reddit.com/r/learnpython/comments/1k48um9/any_free_api_for_getting_news/ . Contains public-apis, Google RSS, Juhe, NewsRank, FreeNewsAPI.io, Headlinefeed and CNN Lite suggestions. This confirms the source of those recommendations, not their present reliability.
- Exact long RSS link recovered: https://news.google.com/rss/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx1YlY4U0FtVnVHZ0pWVXlnQVAB?hl=en-US&gl=US&ceid=US:en . Search tool could not render XML; no parsed live-feed coverage claim.
- Headlinefeed: https://headlinefeed.dev/ . Site title found, readable quotas/docs still unavailable in this retrieval. Peixe.io news identity remains unresolved; no replacement guessed.
- Existing real tests:30 company search attempts,26success/fourfailures, four selected publisher/date checks; sharedwire/issuer feeds; newscatcher compatibility/catalog checks; earlier Eulerpool feed/GDELT/plugin tests. They are not tests of every listed API or every open-source library.

This follow-up updates research records only. It creates no account, subscription, automation or production source integration. Other original suggestions remain in the full registry. Vendor keys are needed for keyed tests, not for all remaining keyless work.
