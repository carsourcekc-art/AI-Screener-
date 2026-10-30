"""Bounded financial gap filling in the existing screener collection path."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import time

import pandas as pd

from .financial_details import fetch_financial_details
from .financial_transactions import insider_total_ownership_change, institutional_total_ownership_change
from .priority_financials import PriorityFinancials, missing


def enrich_financial_fields(frame, asof, destination, *, cache_dir=None, seconds=600,
                            env=None, on_checkpoint=None, progress=None,
                            yahoo_fetcher=None, priority_factory=None, snapshot_cache=None):
    result = frame.copy()
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    if 'Ticker' not in result:
        result['Ticker'] = result['Yahoo Ticker']
    deadline = time.monotonic() + seconds
    detail_deadline = time.monotonic() + seconds * .55
    fetch = yahoo_fetcher or fetch_financial_details
    report = {'asof': str(asof), 'status': 'STARTED', 'yahoo_rows_attempted': 0,
              'yahoo_rows_filled': 0, 'yahoo_failures': 0, 'pending_fields': {},
              'started_at': datetime.now(timezone.utc).isoformat()}

    def save():
        if on_checkpoint is not None:
            on_checkpoint(result)
        if progress is not None:
            progress(f"Financials: {report['yahoo_rows_attempted']} rows checked; {report['yahoo_rows_filled']} rows improved")
        target = destination / 'financial_enrichment_report.json'
        temporary = target.with_suffix('.tmp')
        temporary.write_text(json.dumps(report, indent=2) + '\n')
        temporary.replace(target)

    def assign(index, fields, *, refresh_metadata=False):
        accepted = [name for name in ('EPS Growth This Year', 'LT Debt/Equity', 'Total Debt/Equity',
                                      'Insider Transactions', 'Institutional Transactions')
                    if not missing(fields.get(name)) and missing(result.loc[index].get(name))]
        for name, value in fields.items():
            if name not in result:
                result[name] = pd.Series(index=result.index, dtype=object)
            if result[name].dtype.kind not in {'O', 'U', 'S'} and isinstance(value, str):
                result[name] = result[name].astype(object)
            if refresh_metadata or missing(result.at[index, name]) or any(name.startswith(field + ' ') for field in accepted):
                result.at[index, name] = value

    consecutive_failures = 0
    for index, row in result.iterrows():
        wanted = [name for name in ('EPS Growth This Year', 'LT Debt/Equity', 'Total Debt/Equity')
                  if missing(row.get(name))]
        if not wanted:
            continue
        remaining = detail_deadline - time.monotonic()
        if remaining < 2 or consecutive_failures >= 3:
            break
        symbol = str(row.get('Ticker') if missing(row.get('Yahoo Ticker')) else row.get('Yahoo Ticker'))
        try:
            fields = fetch(symbol, asof, cache_dir or destination, wanted,
                           timeout_seconds=min(20, max(1, remaining)))
        except Exception as exc:
            fields = {'Financial Detail Status': 'SOURCE_FAILED_' + type(exc).__name__}
        report['yahoo_rows_attempted'] += 1
        improved = any(not missing(fields.get(name)) for name in wanted)
        report['yahoo_rows_filled'] += int(improved)
        failed = fields.get('Financial Detail Status') not in {'OK', 'PARTIAL'}
        report['yahoo_failures'] += int(failed)
        consecutive_failures = consecutive_failures + 1 if failed else 0
        assign(index, fields)
        evidence = fields.get('Financial Detail Evidence Path')
        if evidence and Path(evidence).is_file():
            archive = destination / 'yahoo_inputs'
            archive.mkdir(parents=True, exist_ok=True)
            shutil.copy2(evidence, archive / Path(evidence).name)
        save()

    remaining = deadline - time.monotonic()
    if remaining > 12:
        try:
            if priority_factory is None:
                from screener.source_runtime import BoundedHttpClient
                client = BoundedHttpClient(request_limit=525, deadline_seconds=remaining,
                    min_interval_seconds=.05, timeout_seconds=8, max_body_bytes=4_000_000)
                collector = PriorityFinancials(destination, env=env, http=client,
                    seconds=remaining, session_id=str((env or {}).get('GITHUB_RUN_ID', destination.name)))
            else:
                collector = priority_factory(destination, env=env, seconds=remaining)
            result, api_report = collector.apply(result, str(asof))
            report['provider_fills'] = len(api_report.get('fills', []))
        except Exception as exc:
            report['provider_stage_error'] = type(exc).__name__
            checkpoint = destination / 'priority_checkpoint.csv'
            if checkpoint.exists():
                from screener.research import merge_useful
                result = merge_useful(result, pd.read_csv(checkpoint, low_memory=False))

    for index, row in result.iterrows():
        symbol = str(row.get('Ticker') if missing(row.get('Yahoo Ticker')) else row.get('Yahoo Ticker'))
        snapshots = (snapshot_cache or {}).get(symbol, {})
        snapshots = snapshots if isinstance(snapshots, dict) else {}
        for prefix, legacy in (('Insider Form4 Net P/S Activity', 'Insider Transactions'),
                               ('Institutional Holder Sample Transactions', 'Institutional Transactions')):
            assign(index, {prefix + ' ' + suffix: row.get(legacy + ' ' + suffix)
                           for suffix in ('Source', 'Basis', 'Status', 'Retrieved At', 'Report Date', 'Holder Count')})
        for label, function, key in (
                ('Insider Transactions', insider_total_ownership_change, 'insider'),
                ('Institutional Transactions', institutional_total_ownership_change, 'institutional')):
            if missing(row.get(label)):
                assign(index, function(snapshots.get(key), asof, datetime.now(timezone.utc).isoformat()),
                       refresh_metadata=True)
        assign(index, {'Insider Form4 Net P/S Activity % Est': row.get('Insider Transactions % Est'),
                       'Institutional Holder Sample Transactions % Est': row.get('Institutional Transactions % Est')})
    for name in ('EPS Growth This Year', 'Revenue Surprise %', 'LT Debt/Equity',
                 'Total Debt/Equity', 'EPS Surprise', 'Analyst Recom',
                 'Insider Transactions', 'Institutional Transactions'):
        values = result.get(name, pd.Series(index=result.index, dtype=object))
        report['pending_fields'][name] = int(values.map(missing).sum())
        status_prefix = 'Revenue Surprise' if name == 'Revenue Surprise %' else name
        for index, value in values.items():
            if missing(value):
                assign(index, {status_prefix + ' Status': 'NOT_AVAILABLE_WITHIN_SOURCE_BUDGET'})
            elif missing(result.loc[index].get(status_prefix + ' Status')):
                assign(index, {status_prefix + ' Status': 'RETAINED_EXISTING_SOURCE',
                               status_prefix + ' Source': 'Existing collector value; per-field provenance retained when supplied'})
    report['status'] = 'COMPLETE_WITH_GAPS' if any(report['pending_fields'].values()) else 'COMPLETE'
    save()
    return result, report
