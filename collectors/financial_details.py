"""Bounded, cached Yahoo EPS and balance-sheet detail enrichment.

Every provider operation runs in a separate guarded process. This module is
called only for missing fields; it does not collect prices, news, or revenue.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from contextlib import redirect_stdout

import pandas as pd

SCHEMA_VERSION = 2
CACHE_TTL_SECONDS = 6 * 60 * 60
SUPPORTED = {'EPS Growth This Year', 'LT Debt/Equity', 'Total Debt/Equity'}


def _json_safe(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else None
    if hasattr(value, 'item'):
        try:
            return _json_safe(value.item())
        except (ValueError, TypeError):
            pass
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    return str(value)


def _date(value):
    stamp = pd.Timestamp(value)
    if pd.isna(stamp):
        raise ValueError('asof must be a valid date')
    return stamp.date().isoformat()


def _cache_path(destination, symbol, asof):
    safe_symbol = re.sub(r'[^A-Za-z0-9._-]', '_', str(symbol).upper())
    return Path(destination) / 'financial_details' / f'{safe_symbol}_{asof}.json'


def _cache_read(path, symbol, asof, fields):
    try:
        data = json.loads(path.read_text())
        age = time.time() - float(data['cached_at_epoch'])
        available = data.get('requested_fields')
        raw = data.get('raw_input')
        result = data.get('result')
        if (data.get('schema_version') == SCHEMA_VERSION and data.get('symbol') == symbol
                and data.get('asof') == asof and age >= 0 and age <= CACHE_TTL_SECONDS
                and isinstance(available, list) and set(fields).issubset(available)
                and isinstance(raw, dict) and isinstance(result, dict)
                and all(_split_table(raw.get(_source_key(field))) for field in available)):
            return dict(result, **{'Financial Detail Status': 'OK', 'Financial Detail Cache Status': 'HIT'})
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def _kill_group(process):
    if os.name == 'posix':
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif process.poll() is None:
        process.kill()
    try:
        process.communicate(timeout=5)
    except Exception:
        pass


def _worker_command():
    root = Path(__file__).resolve().parents[1]
    runtime = root / 'src' / 'screener' / 'source_runtime.py'
    return [sys.executable, str(runtime), '--guarded-worker', str(os.getpid()),
            sys.executable, str(Path(__file__).resolve()), '--worker']


def _fetch_worker(symbol, asof, fields, timeout_seconds):
    payload = {'symbol': symbol, 'asof': asof, 'fields': fields}
    command = _worker_command()
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, text=True,
                                   start_new_session=(os.name == 'posix'))
    except OSError:
        return None, 'WORKER_START_FAILED'
    try:
        output, _ = process.communicate(json.dumps(payload), timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        _kill_group(process)
        return None, 'WORKER_TIMEOUT'
    except BaseException:
        _kill_group(process)
        raise
    if process.returncode != 0:
        return None, 'SOURCE_UNAVAILABLE'
    try:
        result = json.loads(output)
        if not isinstance(result, dict) or result.get('status') not in {'OK', 'PARTIAL'}:
            return result if isinstance(result, dict) else None, 'SOURCE_UNAVAILABLE'
        raw = result.get('raw_input')
        errors = result.get('source_errors')
        if not isinstance(raw, dict) or not isinstance(errors, dict):
            return None, 'INVALID_WORKER_RESPONSE'
        if ('EPS Growth This Year' in fields and 'earnings_estimate' in raw
                and not _split_table(raw.get('earnings_estimate'))):
            return None, 'INVALID_WORKER_RESPONSE'
        if (set(fields) & {'LT Debt/Equity', 'Total Debt/Equity'}
                and 'balance_sheet' in raw and not _split_table(raw.get('balance_sheet'))):
            return None, 'INVALID_WORKER_RESPONSE'
        return result, 'OK'
    except (ValueError, TypeError):
        return None, 'INVALID_WORKER_RESPONSE'


def _failed_result(fields, status):
    result = {'Financial Detail Status': status, 'Financial Detail Source': 'Yahoo Finance',
              'Financial Detail Retrieved At': datetime.now(timezone.utc).isoformat()}
    for field in fields:
        result[field] = None
        result[field + ' Status'] = status
        result[field + ' Source Status'] = status
        if field in {'LT Debt/Equity', 'Total Debt/Equity'}:
            result[field + ' Source'] = 'Yahoo quarterly balance sheet'
    return result


def _source_key(field):
    return 'earnings_estimate' if field == 'EPS Growth This Year' else 'balance_sheet'


def _split_table(value):
    if not isinstance(value, dict) or not all(isinstance(value.get(k), list) for k in ('index', 'columns', 'data')):
        return False
    return (len(value['data']) == len(value['index'])
            and all(isinstance(row, list) and len(row) == len(value['columns']) for row in value['data']))


def _cache_write(path, symbol, asof, available_fields, raw, result):
    merged_raw, merged_result, available = {}, {}, set()
    try:
        old = json.loads(path.read_text())
        age = time.time() - float(old['cached_at_epoch'])
        if (old.get('schema_version') == SCHEMA_VERSION and old.get('symbol') == symbol
                and old.get('asof') == asof and 0 <= age <= CACHE_TTL_SECONDS
                and isinstance(old.get('raw_input'), dict) and isinstance(old.get('result'), dict)
                and isinstance(old.get('requested_fields'), list)
                and set(old['requested_fields']).issubset(SUPPORTED)
                and all(_split_table(old['raw_input'].get(_source_key(field)))
                        for field in old['requested_fields'])):
            merged_raw.update(old['raw_input'])
            merged_result.update(old['result'])
            available.update(old['requested_fields'])
    except (OSError, ValueError, TypeError, KeyError):
        pass
    merged_raw.update(raw)
    merged_result.update(result)
    available.update(available_fields)
    envelope = {'schema_version': SCHEMA_VERSION, 'symbol': symbol, 'asof': asof,
                'requested_fields': sorted(available), 'cached_at_epoch': time.time(),
                'source_status': 'OK', 'raw_input': merged_raw, 'result': merged_result}
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(_json_safe(envelope), allow_nan=False) + '\n')
    temporary.replace(path)


def fetch_financial_details(symbol, asof, destination, fields, *, timeout_seconds=20):
    """Return requested EPS/debt fields and explicit source metadata.

    `destination` is a cache directory. Only successful same-asof entries are
    reused, for at most six hours. Each non-cache request is killable as a
    process group and is bounded by `timeout_seconds`.
    """
    symbol = str(symbol or '').strip().upper()
    if not symbol:
        return {'Financial Detail Status': 'INVALID_SYMBOL'}
    try:
        asof = _date(asof)
        timeout_seconds = float(timeout_seconds)
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError
    except (ValueError, TypeError, OverflowError):
        return {'Financial Detail Status': 'INVALID_ARGUMENT'}
    if isinstance(fields, str):
        fields = [fields]
    fields = sorted(set(fields or []) & SUPPORTED)
    if not fields:
        return {'Financial Detail Status': 'NO_SUPPORTED_FIELDS'}
    path = _cache_path(destination, symbol, asof)
    cached = _cache_read(path, symbol, asof, fields)
    if cached is not None:
        cached['Financial Detail Evidence Path'] = str(path)
        return cached
    worker, status = _fetch_worker(symbol, asof, fields, timeout_seconds)
    if status != 'OK':
        return _failed_result(fields, status)
    from .field_enrichment import yahoo_current_fy_eps_growth
    from .balance_ratios import long_term_debt_equity, total_debt_equity

    retrieved = datetime.now(timezone.utc).isoformat()
    raw = worker.get('raw_input', {})
    source_errors = worker.get('source_errors', {})
    if not isinstance(raw, dict) or not isinstance(source_errors, dict):
        return _failed_result(fields, 'INVALID_WORKER_RESPONSE')
    available = set()
    result = {'Financial Detail Status': 'OK', 'Financial Detail Source': 'Yahoo Finance',
              'Financial Detail Retrieved At': retrieved, 'Financial Detail Cache Status': 'MISS',
              'Financial Detail Evidence Path': str(path)}
    if 'EPS Growth This Year' in fields:
        estimate_data = raw.get('earnings_estimate')
        if _split_table(estimate_data):
            available.add('EPS Growth This Year')
            eps = yahoo_current_fy_eps_growth(pd.DataFrame(**estimate_data))
        else:
            eps = {'value': None, 'status': source_errors.get('earnings_estimate', 'SOURCE_UNAVAILABLE')}
        result.update({'EPS Growth This Year': eps.get('value'),
                       'EPS Growth This Year Status': eps.get('status'),
                       'EPS Growth This Year Source': eps.get('source', 'Yahoo get_earnings_estimate 0y row'),
                       'EPS Growth This Year Basis': eps.get('basis', 'change_vs_absolute_prior_year_eps'),
                       'EPS Growth This Year Forecast EPS': eps.get('forecast_eps'),
                       'EPS Growth This Year Prior EPS': eps.get('prior_year_eps'),
                       'EPS Growth This Year Fiscal Horizon': eps.get('fiscal_horizon', '0y current fiscal year'),
                       'EPS Growth This Year Definition': eps.get('definition',
                           'current_fy_gaap_eps_estimate_change_vs_absolute_prior_year_eps_v1'),
                       'EPS Growth This Year Source Status': source_errors.get('earnings_estimate', 'OK' if 'EPS Growth This Year' in available else 'SOURCE_UNAVAILABLE')})
    if 'LT Debt/Equity' in fields or 'Total Debt/Equity' in fields:
        balance_data = raw.get('balance_sheet')
        if _split_table(balance_data):
            available.update(set(fields) & {'LT Debt/Equity', 'Total Debt/Equity'})
            table = pd.DataFrame(**balance_data)
        else:
            table = None
        balance_status = source_errors.get('balance_sheet', 'OK' if table is not None else 'SOURCE_UNAVAILABLE')
        if 'LT Debt/Equity' in fields:
            result.update(long_term_debt_equity(table, asof, retrieved))
            result['LT Debt/Equity Source Status'] = balance_status
        if 'Total Debt/Equity' in fields:
            result.update(total_debt_equity(table, asof, retrieved))
            result['Total Debt/Equity Source Status'] = balance_status
    if not set(fields).issubset(available):
        result['Financial Detail Status'] = 'PARTIAL' if available else 'SOURCE_UNAVAILABLE'
    result = _json_safe(result)
    if available:
        path.parent.mkdir(parents=True, exist_ok=True)
        cache_raw = {key: raw[key] for key in ('earnings_estimate', 'balance_sheet') if key in raw}
        _cache_write(path, symbol, asof, available, cache_raw, result)
    return result


def _worker():
    payload = json.load(sys.stdin)
    fields = payload['fields']
    import yfinance as yf
    raw, source_errors = {}, {}
    with redirect_stdout(sys.stderr):
        try:
            ticker = yf.Ticker(payload['symbol'])
        except Exception:
            ticker = None
            source_errors['ticker'] = 'SOURCE_UNAVAILABLE'
        if 'EPS Growth This Year' in fields:
            try:
                if ticker is None:
                    raise ValueError
                estimate = ticker.get_earnings_estimate()
                if estimate is None or estimate.empty:
                    raise ValueError
                raw['earnings_estimate'] = estimate.to_dict(orient='split')
            except Exception:
                source_errors['earnings_estimate'] = 'SOURCE_UNAVAILABLE'
        if set(fields) & {'LT Debt/Equity', 'Total Debt/Equity'}:
            try:
                if ticker is None:
                    raise ValueError
                table = ticker.get_balance_sheet(freq='quarterly')
                if table is None or table.empty:
                    raise ValueError
                raw['balance_sheet'] = table.to_dict(orient='split')
            except Exception:
                source_errors['balance_sheet'] = 'SOURCE_UNAVAILABLE'
    status = 'OK' if not source_errors else 'PARTIAL' if raw else 'SOURCE_UNAVAILABLE'
    print(json.dumps({'status': status, 'raw_input': _json_safe(raw),
                      'source_errors': source_errors}, allow_nan=False))


if __name__ == '__main__' and '--worker' in sys.argv:
    _worker()
