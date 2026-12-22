# Single native TradingView screener

Production workflow: ../../.github/workflows/tradingview_weekly.yml in the original private repository.
The runner uses its native GitHub token to write private release assets. Monthly CSV and recovery state are retained; Parquet is regenerated from the CSV with exact typed readback. Google Drive uses the existing SCREENER_DRIVE_RCLONE_CONFIG secret and configured private folder. Absence of this secret does not prevent native GitHub collection and publication. If configured Drive errors, the backup restores verified GitHub files and retries delivery without recollecting. A missing credential is reported explicitly.

The primary and recovery schedule uses America/Chicago and an NYSE session calendar. Before 6 AM, the previous calendar date is used, and actual timestamps are preserved. A separate manual snapshot explicitly preserves a second observation. A failed run leaves a short lived checkpoint artifact; no successful run artifact is required.

See FIELDS.md and tests for schema, safeguards, and coverage definitions. The prior workbook and prior monthly releases remain untouched.
