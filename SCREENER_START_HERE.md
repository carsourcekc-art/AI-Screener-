# Screener

## Run the screener

[Open the Run Screener button](https://github.com/carsourcekc-art/AI-Screener-/actions/workflows/streamlined-screener.yml)

Select **Run workflow**, choose the universe sizes and select **Run workflow** again. Sign in to the GitHub account with access to this private repository.

## Change settings

On the run screen, change the TradingView universe size or Finviz result limit. To change the Finviz filters for one run, paste the comma separated Finviz filter string into **Finviz filters**. Leave it blank to use the saved settings. The settings for each run are saved beside its results. A filter string is sent to Finviz; free Finviz may not enforce custom Elite filters. Check the returned data before relying on exact filters.

To change the saved defaults, open [screener settings](streamlined_screener/config.json) and edit the file on GitHub. The Finviz filter string is the `finviz_filters` setting. Changing a saved default alone does not start a run.

## Saved results

[Open saved results](screener_results/)

The Finviz CSV uses names such as `110226gitwiz.csv` for November 2, 2026. Later runs on the same day use `1102262gitwiz.csv`, `1102263gitwiz.csv` and so on. Matching micro, small, mid, workbook and settings files share the same date and run number. Dates use Central time. The settings file also records whether the run was partial or complete.

Results are saved to this private repository. No automatic deletion is enabled. GitHub's temporary run artifact is separate and expires after three days. If saving to the repository fails, the run and its artifact show the failure; download the artifact before it expires.
