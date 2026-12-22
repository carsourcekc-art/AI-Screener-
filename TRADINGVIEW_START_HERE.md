# TradingView Screener

## [Start a run, view recent runs, or check progress](https://github.com/carsourcekc-art/AI-Screener-/actions/workflows/tradingview_weekly.yml)

## [Past results, summaries and monthly CSV downloads](https://github.com/carsourcekc-art/AI-Screener-/releases?q=daily-csv)

TradingView runs in this original private repository on trading days at 8:30 PM Central with a 9:45 PM recovery run. Recovery waits for active work and skips a date already saved. Manual run and additional snapshot options are available in Actions.

GitHub retains verified monthly CSV files. Parquet is generated from the same CSV and verified locally; Google Drive receives both when the private runner Drive connection is configured and verified. The run summary reports actual Drive status.

[Historical weekly workbooks and summaries](weekly_tradingview/past_runs/README.md) and [previous monthly archives](https://github.com/carsourcekc-art/AI-Screener-/releases?q=tradingview-month) remain available.
