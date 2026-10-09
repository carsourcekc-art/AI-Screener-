import json
from pathlib import Path
import sys
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'collectors'))
from field_enrichment import TestedEnrichment as Client
from ratio_source_candidates import tradingview_ratio_candidate, apply_tradingview_ratio_candidates


def inputs():
    values = {'name': 'TEST', 'is_primary': True, 'time': pd.Timestamp('2026-10-08T20:00Z').timestamp(),
              'quick_ratio_fq': 2.345, 'long_term_debt_to_equity_fq': .2345,
              'fiscal_period_end_fq': pd.Timestamp('2026-06-30T00:00Z').timestamp(),
              'earnings_release_trading_date_fq': pd.Timestamp('2026-08-01T00:00Z').timestamp()}
    metadata = {'source_symbol': 'NASDAQ:TEST', 'http_status': 200,
                'fetched_at': '2026-10-09T07:00:00Z'}
    return values, metadata


def evaluate(values=None, metadata=None, **kwargs):
    v, m = inputs()
    return tradingview_ratio_candidate(v if values is None else values, m if metadata is None else metadata,
        kwargs.pop('field', 'Quick Ratio'), kwargs.pop('session_date', '2026-10-08'),
        kwargs.pop('cutoff', '2026-10-09T07:10:00Z'), **kwargs)


@pytest.mark.parametrize('change,status', [
    ({'quick_ratio_fq': np.inf}, 'MISSING_CANDIDATE'),
    ({'quick_ratio_fq': -1}, 'NOT_APPLICABLE_OR_INVALID_QUICK_RATIO'),
    ({'is_primary': False}, 'UNVERIFIED_SOURCE_RESPONSE'),
    ({'time': pd.Timestamp('2026-10-09T20:00Z').timestamp()}, 'SNAPSHOT_SESSION_MISMATCH'),
    ({'fiscal_period_end_fq': None}, 'MISSING_FINANCIAL_DATE'),
    ({'earnings_release_trading_date_fq': None}, 'MISSING_FINANCIAL_DATE'),
    ({'earnings_release_trading_date_fq': pd.Timestamp('2026-05-01T00:00Z').timestamp()}, 'FINANCIAL_DATE_MISMATCH'),
    ({'earnings_release_trading_date_fq': pd.Timestamp('2026-10-09T00:00Z').timestamp()}, 'FINANCIAL_DATE_MISMATCH'),
    ({'fiscal_period_end_fq': pd.Timestamp('2025-06-30T00:00Z').timestamp()}, 'STALE_FINANCIAL_PERIOD'),
])
def test_candidate_withholds_invalid_or_undated_values(change, status):
    values, _ = inputs(); values.update(change)
    candidate = evaluate(values)
    assert candidate['status'] == status
    assert 'value' not in candidate


@pytest.mark.parametrize('change,status', [
    ({'http_status': 500}, 'UNVERIFIED_SOURCE_RESPONSE'),
    ({'source_symbol': 'NASDAQ:OTHER'}, 'SOURCE_SYMBOL_MISMATCH'),
    ({'source_symbol': None}, 'SOURCE_SYMBOL_MISMATCH'),
    ({'fetched_at': '2026-10-08T07:00:00Z'}, 'SNAPSHOT_SESSION_MISMATCH'),
    ({'fetched_at': 'bad'}, 'INVALID_CAPTURE_DATE'),
])
def test_response_identity_and_retrieval_date_are_required(change, status):
    _, metadata = inputs(); metadata.update(change)
    candidate = evaluate(metadata=metadata)
    assert candidate['status'] == status
    assert 'value' not in candidate


def test_current_capture_cannot_backfill_old_archives_or_future_financials():
    assert evaluate(session_date='2026-10-07')['status'] == 'SNAPSHOT_SESSION_MISMATCH'
    assert evaluate(cutoff='2026-10-09')['status'] == 'INVALID_CAPTURE_DATE'
    assert evaluate(industry='Banks - Regional')['status'] == 'NOT_APPLICABLE_OR_INVALID_QUICK_RATIO'
    values, _ = inputs(); values['quick_ratio_fq'] = 0
    assert evaluate(values)['value'] == 0
    values['long_term_debt_to_equity_fq'] = -.5
    assert evaluate(values, field='LT Debt/Equity')['value'] == -.5


def test_lt_component_pair_is_verified_when_present_without_zero_inference():
    values, _ = inputs(); values.update(long_term_debt_fq=23.45, shrhldrs_equity_fq=100)
    assert evaluate(values, field='LT Debt/Equity')['components']['long_term_debt_fq'] == 23.45
    values['shrhldrs_equity_fq'] = 0
    assert evaluate(values, field='LT Debt/Equity')['status'] == 'INVALID_COMPONENT'
    values['shrhldrs_equity_fq'] = 200
    assert evaluate(values, field='LT Debt/Equity')['status'] == 'PROVIDER_COMPONENT_MISMATCH'
    values['long_term_debt_fq'] = None
    assert evaluate(values, field='LT Debt/Equity')['status'] == 'INVALID_COMPONENT'


def test_preferred_source_replaces_unaccepted_ratios_and_preserves_total_debt_without_requests(tmp_path):
    http = Mock(); http.request.side_effect = AssertionError('no ratio network request allowed')
    client = Client('2026-10-08', '2026-10-09T07:10:00Z', tmp_path, tmp_path, session=http, budget_seconds=0)
    client.tv['TEST'], client.tv_meta['TEST'] = inputs()
    frame = pd.DataFrame([{'Ticker': 'TEST', 'Quick Ratio': 99., 'LT Debt/Equity': 88.,
                           'Total Debt/Equity': .7, 'Total Debt/Equity Source': 'accepted'}])
    apply_tradingview_ratio_candidates(frame, client)
    assert frame.loc[0, 'Quick Ratio'] == 2.345
    assert frame.loc[0, 'LT Debt/Equity'] == .2345
    assert frame.loc[0, 'Total Debt/Equity'] == .7
    assert frame.loc[0, 'Total Debt/Equity Source'] == 'accepted'
    assert frame.loc[0, 'Quick Ratio Report Date'] == '2026-08-01'
    assert frame.loc[0, 'LT Debt/Equity Period End'] == '2026-06-30'
    assert client.fields['TEST']['Quick Ratio']['previous_value'] == 99.
    assert client.fields['TEST']['Quick Ratio']['conflict'] is True
    http.request.assert_not_called()


def test_missing_only_mode_retains_provider_and_invalid_candidate_never_erases_it(tmp_path):
    client = Client('2026-10-08', '2026-10-09T07:10:00Z', tmp_path, tmp_path)
    client.tv['TEST'], client.tv_meta['TEST'] = inputs()
    frame = pd.DataFrame([{'Ticker': 'TEST', 'Quick Ratio': 9., 'LT Debt/Equity': np.nan}])
    apply_tradingview_ratio_candidates(frame, client, prefer_validated=False)
    assert frame.loc[0, 'Quick Ratio'] == 9.
    assert frame.loc[0, 'LT Debt/Equity'] == .2345
    client.tv['TEST']['quick_ratio_fq'] = np.inf
    apply_tradingview_ratio_candidates(frame, client)
    assert frame.loc[0, 'Quick Ratio'] == 9.


def test_rejected_alternative_preserves_selected_sec_record_and_csv_provenance(tmp_path):
    client = Client('2026-10-08', '2026-10-09T07:10:00Z', tmp_path, tmp_path)
    client.tv['TEST'], client.tv_meta['TEST'] = inputs()
    client.tv['TEST']['earnings_release_trading_date_fq'] = None
    selected = {'value': 9., 'source': 'SEC', 'value_source': 'SEC', 'status': 'OK',
                'used_candidate': True, 'period_end': '2026-06-30'}
    client.fields['TEST'] = {'Quick Ratio': dict(selected)}
    frame = pd.DataFrame([{'Ticker': 'TEST', 'Quick Ratio': 9., 'Quick Ratio Source': 'SEC',
                           'Quick Ratio Filed': '2026-08-01', 'LT Debt/Equity': np.nan}])
    before = frame.copy()
    apply_tradingview_ratio_candidates(frame, client)
    pd.testing.assert_frame_equal(before, frame)
    record = client.fields['TEST']['Quick Ratio']
    assert {key: record[key] for key in selected} == selected
    assert record['tradingview_alternative']['candidate_status'] == 'MISSING_FINANCIAL_DATE'
    assert record['tradingview_alternative']['used_candidate'] is False


def test_broad_saved_current_benchmark_matches_dated_eligible_candidates():
    path = ROOT / 'docs/evidence/batch14_current_finviz_ratio_scan_2026-10-09.json'
    raw = json.loads(path.read_text())
    comparison = pd.read_csv(ROOT / 'docs/evidence/batch14_current_finviz_ratio_comparison_2026-10-09.csv').set_index('Ticker')
    counts = {field: [0, 0, 0] for field in ('Quick Ratio', 'LT Debt/Equity')}
    for batch in raw['batches']:
        for item in batch['response']['data']:
            values = dict(zip(batch['request']['payload']['columns'], item['d']))
            metadata = {**batch['metadata'], 'source_symbol': item['s']}
            ticker = item['s'].split(':')[1]
            for field in counts:
                candidate = tradingview_ratio_candidate(values, metadata, field, '2026-10-08', '2026-10-09T12:00:00Z')
                if 'value' not in candidate:
                    continue
                reference = float(comparison.loc[ticker, field])
                assert np.isfinite(reference)
                delta = abs(candidate['value'] - reference)
                counts[field][0] += 1
                counts[field][1] += delta <= .00500001
                counts[field][2] += delta <= max(.01, abs(reference) * .05)
    assert counts == {'Quick Ratio': [356, 356, 356], 'LT Debt/Equity': [359, 357, 359]}
