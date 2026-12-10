# Run the TradingView screener

## Local portal

Install Python 3.12 and run these commands from this folder.

    python -m pip install -r requirements.txt
    python portal.py

Open http://127.0.0.1:8765 on the same computer. The main page links to Screener Runs and Recent Results. Start a run on the Runs page. Results link to the latest weekly workbook and a short Market Summary. The portal is local and stores run history and workbooks in weekly_results.

## GitHub

In the screener repository the workflow lives at .github/workflows/tradingview_weekly.yml. GitHub requires the workflow on its default branch before the Run workflow button becomes available. The run history is on the workflow page. The Past Run Downloads page lists runs by date and links to their Excel downloads and brief summaries. The workflow restores the most recent workbook for the week before collecting and uploads a new downloadable revision after the file finishes. The latest revision contains prior snapshots from that week. The default branch workflow is manual.

## Workbook and dates

Trading Days links to each snapshot, All Stocks contains one full copy of each snapshot, News retains at most five stories per ticker, and Market Summary summarizes market and sector ETF moves. Columns can be filtered directly in Excel by trading date, run time, cap group, sector, industry or any stock field. The snapshots retain the headline shown at that run. Runs before 5 a.m. Central use the previous calendar date. A second run creates another snapshot and preserves earlier stock rows. Close prices are TradingView snapshots as observed during the run. The cutoff labels the run and does not backfill an earlier market snapshot.

The news limit applies to the workbook. The collector ranks incoming news captured from TradingView and previous retained stories, and keeps one per available day first. It fills extra spots by rank and lets a distinct catalyst displace a generic headline. Exact and very similar titles are grouped. Publisher names are recorded when recognizable in the TradingView link. TradingView links are saved directly.

Industry names follow TradingView classifications. Electric Utilities, Gas Distributors, Environmental Services, Major Banks and Food Specialty/Candy are the closest available categories. These categories cover some additional listings, and narrower provider classifications can be adjusted in universe.py. Company names catch recognizable SPACs in broad industries. The screen permits primary U.S. common shares, including qualifying OTC listings.

The Market Summary uses four broad index ETF proxies and up to three leading and lagging sector ETFs, plus up to three market headlines when available. Missing market readings and source errors are reported. Repeat captures use the same weekly file. The optional ticker and news limits are for testing.
