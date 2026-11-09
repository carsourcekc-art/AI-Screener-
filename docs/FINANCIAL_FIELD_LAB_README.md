# Financial field comparison lab

This tool compares a pinned Finviz CSV with the production screener CSV and any source result CSVs added to the config. It supports the next six fields:

- Revenue Surprise
- EPS Next Q
- EPS Surprise
- Analyst Recom
- EPS Growth This Year
- EPS Growth Quarter

It uses identical tickers and cutoff for every source. Results include each ticker and field, both values, the raw gap, missing cases, display matches, mean absolute gap and worst gap. Percent fields use percentage points. EPS Next Q uses dollars per share. Analyst Recom uses the 1 to 5 rating scale.

Run it offline:

```bash
python scripts/compare_financial_fields.py --config config/field_lab/financial_six_template.json
```

The starter config uses ten tickers selected from the October 30 Finviz file and the saved production run. It makes zero API calls. Add a source CSV to `candidate_sources` to compare that source using the same cases. Source fetching is deliberately separate from comparison so a later API adapter can be added without changing the field comparison rules.

The initial saved-data comparison is a baseline only. It does not resolve any field, validate live provider access, or replace live testing. Do not use a later-date API value as a historical October 30 value without recording the source date and period.

For a manual GitHub Actions comparison, run **Financial Field CSV Comparison** on the working branch. It reads only committed CSVs and does not need API secrets.
