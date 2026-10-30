import json
import pandas as pd
import pytest

from collectors.balance_ratios import long_term_debt_equity, total_debt_equity
from collectors.field_enrichment import (TestedEnrichment, fiscal_year_eps_growth, revenue_surprise_candidate,
    yahoo_current_fy_eps_growth)
from collectors import financial_details


def test_revenue_surprise_requires_matching_evidence_and_checks_source_percent():
    row = {'revenue_fq': 120, 'revenue_forecast_fq': 100,
           'revenue_surprise_percent_fq': 20, 'fiscal_period_end_fq': '2026-09-30',
           'earnings_release_trading_date_fq': '2026-10-20', 'currency': 'USD'}
    result = revenue_surprise_candidate(row, cutoff='2026-10-30')
    assert result['status'] == 'OK_MATCHED_PERIOD'
    assert result['value'] == 20
    assert result['unit'] == 'TradingView revenue metric units'
    assert revenue_surprise_candidate({**row, 'currency': None})['value'] is None
    assert revenue_surprise_candidate({**row, 'revenue_surprise_percent_fq': 8})['status'] == 'SOURCE_PERCENT_MISMATCH'
    assert revenue_surprise_candidate({**row, 'earnings_release_trading_date_fq': '2026-11-01'}, cutoff='2026-10-30')['value'] is None
    assert revenue_surprise_candidate({**row, 'fiscal_period_end_fq': '2026-10-25'}, cutoff='2026-10-30')['value'] is None


def test_eps_growth_requires_adjacent_fiscal_year_identity():
    assert fiscal_year_eps_growth(2, 3, 2025, 2026) == 50
    assert fiscal_year_eps_growth(-2, -3, 2025, 2026) == -50
    assert fiscal_year_eps_growth(-3, -2, 2025, 2026) == 100/3
    assert fiscal_year_eps_growth(2, 3, 2024, 2026) is None
    assert fiscal_year_eps_growth(2, 3, None, 2026) is None


def test_unavailable_revenue_pair_preserves_value_and_provenance(tmp_path):
    enrichment = TestedEnrichment('2026-10-30', '2026-10-30T20:00:00Z', tmp_path, tmp_path)
    enrichment.tv_loaded = True
    frame = pd.DataFrame([{'Ticker': 'ABC', 'Revenue Surprise %': 12}])
    result = enrichment.apply_tradingview(frame)
    assert result.at[0, 'Revenue Surprise %'] == 12
    record = enrichment.fields['ABC']['Revenue Surprise %']
    assert record['value'] == 12
    assert record['used_candidate'] is False
    assert record['candidate_validation_status'] == 'UNVERIFIED_PERIOD_CURRENCY_UNITS_OR_RELEASE'


def test_yahoo_current_fy_uses_0y_estimate_against_prior_year_eps():
    table = pd.DataFrame({'avg': [3.0, 99], 'yearAgoEps': [2.0, 2], 'growth': [.5, 48]},
                         index=['0y', '1y'])
    result = yahoo_current_fy_eps_growth(table)
    assert result['value'] == 50
    assert result['basis'] == 'change_vs_absolute_prior_year_eps'
    assert result['fiscal_horizon'] == '0y current fiscal year'
    assert result['source'] == 'Yahoo get_earnings_estimate 0y row'
    assert yahoo_current_fy_eps_growth(table.iloc[0:0])['value'] is None
    zero = table.copy()
    zero.loc['0y', 'yearAgoEps'] = 0
    assert yahoo_current_fy_eps_growth(zero)['status'] == 'ZERO_PRIOR_FY_EPS'
    loss = table.copy()
    loss.loc['0y', ['avg', 'yearAgoEps']] = [-3, -2]
    assert yahoo_current_fy_eps_growth(loss)['value'] == -50
    loss.loc['0y', ['avg', 'yearAgoEps']] = [-2, -3]
    assert yahoo_current_fy_eps_growth(loss)['value'] == pytest.approx(100/3)


def test_debt_ratios_use_same_period_and_distinct_debt_definitions():
    table = pd.DataFrame([[30, 35], [20, 40], [100, 100]],
                         index=['Long Term Debt', 'Total Debt', 'Stockholders Equity'],
                         columns=['2026-06-30', '2026-03-31'])
    lt = long_term_debt_equity(table, '2026-07-01')
    total = total_debt_equity(table, '2026-07-01')
    assert lt['LT Debt/Equity'] == .3
    assert total['Total Debt/Equity'] == .2
    assert lt['LT Debt/Equity Period End'] == total['Total Debt/Equity Period End'] == '2026-06-30'
    no_total = total_debt_equity(table.drop(index='Total Debt'), '2026-07-01')
    assert pd.isna(no_total['Total Debt/Equity'])
    assert no_total['Total Debt/Equity Status'] == 'MISSING_COMPONENT'


def test_financial_details_uses_mock_worker_and_reuses_matching_cache(tmp_path, monkeypatch):
    raw = {'earnings_estimate': {'index': ['0y'], 'columns': ['avg', 'yearAgoEps'],
                                 'data': [[3, 2]]},
           'balance_sheet': {'index': ['Long Term Debt', 'Total Debt', 'Stockholders Equity'],
                             'columns': ['2026-06-30'], 'data': [[30], [40], [100]]}}
    calls = []
    def fake_worker(symbol, asof, fields, timeout):
        calls.append((symbol, asof, fields, timeout))
        return {'raw_input': raw, 'source_errors': {}, 'status': 'OK'}, 'OK'
    monkeypatch.setattr(financial_details, '_fetch_worker', fake_worker)
    fields = ['EPS Growth This Year', 'LT Debt/Equity', 'Total Debt/Equity']
    result = financial_details.fetch_financial_details('abc', '2026-07-01', tmp_path, fields)
    assert result['EPS Growth This Year'] == 50
    assert result['LT Debt/Equity'] == .3
    assert result['Total Debt/Equity'] == .4
    assert result['Financial Detail Cache Status'] == 'MISS'
    assert result['Financial Detail Evidence Path'] == str(financial_details._cache_path(tmp_path, 'ABC', '2026-07-01'))
    cached = financial_details.fetch_financial_details('ABC', '2026-07-01', tmp_path, fields)
    assert cached['Financial Detail Cache Status'] == 'HIT'
    assert cached['Financial Detail Evidence Path'] == result['Financial Detail Evidence Path']
    assert len(calls) == 1


def test_financial_details_reports_timeout_without_data(tmp_path, monkeypatch):
    monkeypatch.setattr(financial_details, '_fetch_worker', lambda *args: (None, 'WORKER_TIMEOUT'))
    result = financial_details.fetch_financial_details('ABC', '2026-07-01', tmp_path,
                                                       ['EPS Growth This Year'])
    assert result['Financial Detail Status'] == 'WORKER_TIMEOUT'
    assert result['EPS Growth This Year'] is None
    assert result['EPS Growth This Year Source Status'] == 'WORKER_TIMEOUT'


def test_financial_details_keeps_eps_when_balance_endpoint_fails_and_retries_missing_field(tmp_path, monkeypatch):
    eps_raw = {'earnings_estimate': {'index': ['0y'], 'columns': ['avg', 'yearAgoEps'],
                                    'data': [[3, 2]]}}
    calls = []
    def fake_worker(symbol, asof, fields, timeout):
        calls.append(tuple(fields))
        if 'EPS Growth This Year' in fields:
            return {'raw_input': eps_raw, 'source_errors': {'balance_sheet': 'SOURCE_UNAVAILABLE'},
                    'status': 'PARTIAL'}, 'OK'
        return {'raw_input': {}, 'source_errors': {'balance_sheet': 'SOURCE_UNAVAILABLE'},
                'status': 'SOURCE_UNAVAILABLE'}, 'SOURCE_UNAVAILABLE'
    monkeypatch.setattr(financial_details, '_fetch_worker', fake_worker)
    result = financial_details.fetch_financial_details('ABC', '2026-07-01', tmp_path,
        ['EPS Growth This Year', 'Total Debt/Equity'])
    assert result['Financial Detail Status'] == 'PARTIAL'
    assert result['EPS Growth This Year'] == 50
    assert result['Total Debt/Equity Status'] == 'SOURCE_UNAVAILABLE'
    cache = financial_details._cache_path(tmp_path, 'ABC', '2026-07-01')
    assert json.loads(cache.read_text())['requested_fields'] == ['EPS Growth This Year']
    hit = financial_details.fetch_financial_details('ABC', '2026-07-01', tmp_path,
        ['EPS Growth This Year'])
    assert hit['Financial Detail Cache Status'] == 'HIT'
    retry = financial_details.fetch_financial_details('ABC', '2026-07-01', tmp_path,
        ['Total Debt/Equity'])
    assert retry['Financial Detail Status'] == 'SOURCE_UNAVAILABLE'
    assert len(calls) == 2


def test_malformed_cache_is_ignored_and_malformed_worker_is_explicit(tmp_path, monkeypatch):
    path = financial_details._cache_path(tmp_path, 'ABC', '2026-07-01')
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({'schema_version': financial_details.SCHEMA_VERSION,
        'symbol': 'ABC', 'asof': '2026-07-01', 'cached_at_epoch': __import__('time').time(),
        'requested_fields': ['EPS Growth This Year'], 'raw_input': {}, 'result': {'x': 1},
        'source_status': 'OK'}))
    monkeypatch.setattr(financial_details, '_fetch_worker', lambda *args:
        ({'raw_input': {}, 'source_errors': {}, 'status': 'OK'}, 'OK'))
    result = financial_details.fetch_financial_details('ABC', '2026-07-01', tmp_path,
        ['EPS Growth This Year'])
    assert result['Financial Detail Status'] == 'SOURCE_UNAVAILABLE'
    assert result['EPS Growth This Year Status'] == 'SOURCE_UNAVAILABLE'
