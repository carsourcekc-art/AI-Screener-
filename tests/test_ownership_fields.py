import json
from pathlib import Path
import sys
import tempfile

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'collectors'))
from field_enrichment import TestedEnrichment as EnrichmentClient
from ownership_fields import (sec_outstanding_shares, sanitize_sec_share_cache,
                              annotate_ownership_sources, apply_current_share_basis,
                              insider_input_basis)


def facts(tag, rows, namespace='dei'):
    return {'facts': {namespace: {tag: {'units': {'shares': rows}}}}}


def test_sec_rejects_eps_average_and_uses_dated_instant_shares():
    row = {'val': 100, 'end': '2026-09-20', 'filed': '2026-09-25'}
    average = facts('WeightedAverageNumberOfSharesOutstandingBasic', [row], 'us-gaap')
    assert sec_outstanding_shares(average, '2026-10-07')['value'] is None
    data = facts('EntityCommonStockSharesOutstanding', [row, {**row, 'val': 200, 'filed': '2026-10-08'}])
    actual = sec_outstanding_shares(data, '2026-10-07')
    assert actual == {'value': 100, 'status': 'OK', 'basis': 'dei:EntityCommonStockSharesOutstanding',
                      'as_of': '2026-09-20', 'filed': '2026-09-25'}
    data = facts('CommonStockSharesOutstanding', [row], 'us-gaap')
    assert sec_outstanding_shares(data, '2026-10-07')['value'] == 100


def test_sec_rejects_future_stale_duration_invalid_and_conflicting_counts():
    valid = {'val': 100, 'end': '2026-09-20', 'filed': '2026-09-25'}
    for change in [{'start': '2026-07-01'}, {'end': '2026-10-09'}, {'end': '2025-09-20'},
                   {'val': -1}, {'val': np.inf}, {'val': 0}]:
        assert sec_outstanding_shares(facts('EntityCommonStockSharesOutstanding', [{**valid, **change}]), '2026-10-07')['value'] is None
    result = sec_outstanding_shares(facts('EntityCommonStockSharesOutstanding', [valid, {**valid, 'val': 200}]), '2026-10-07')
    assert result['status'] == 'CONFLICTING_INSTANT_SHARE_FACTS'


def test_old_share_cache_cannot_hide_fix_and_other_facts_survive():
    old = {'SEC Shares Outstanding': 120, 'SEC Sales Latest': 500, 'SEC Facts Complete': True}
    cleaned = sanitize_sec_share_cache(old)
    assert pd.isna(cleaned['SEC Shares Outstanding'])
    assert cleaned['SEC Sales Latest'] == 500
    assert old['SEC Shares Outstanding'] == 120
    verified = {**old, 'SEC Shares Outstanding Basis': 'dei:EntityCommonStockSharesOutstanding'}
    assert sanitize_sec_share_cache(verified)['SEC Shares Outstanding'] == 120


def client(folder, tv):
    result = EnrichmentClient('2026-10-07', '2026-10-08T06:00:00Z', folder, folder)
    result.tv, result.tv_loaded = tv, True
    result.tv_meta = {key: {'fetched_at': '2026-10-08T06:00:00Z'} for key in tv}
    return result


def test_same_response_share_base_and_repeat_preserve_first_conflict():
    with tempfile.TemporaryDirectory() as folder:
        c = client(folder, {'EXAMPLE': {'total_shares_outstanding_current': 100,
                                      'float_shares_outstanding_current': 80}})
        frame = pd.DataFrame([{'Ticker': 'EXAMPLE', 'Shares Outstanding': 90., 'Shares Float': 80.,
                               'Float Source': 'TradingView float shares', 'Market Cap': 999.,
                               'Shares Outstanding As Of': '2026-06-30', 'Insider Ownership': 10.}])
        result = apply_current_share_basis(frame, c)
        assert result.loc[0, 'Shares Outstanding'] == 100
        assert result.loc[0, 'Float %'] == 80
        assert result.loc[0, 'Float Denominator Shares'] == 100
        assert result.loc[0, 'Market Cap'] == 999
        assert result.loc[0, 'Insider Ownership'] == 10
        assert pd.isna(result.loc[0, 'Shares Outstanding As Of'])
        first = dict(c.fields['EXAMPLE']['Shares Outstanding'])
        apply_current_share_basis(result, c)
        assert c.fields['EXAMPLE']['Shares Outstanding'] == first
        assert first['previous_value'] == 90


def test_unavailable_or_mismatched_pair_keeps_working_share_value():
    for tv in [{}, {'total_shares_outstanding_current': 0, 'float_shares_outstanding_current': 80},
               {'total_shares_outstanding_current': 60, 'float_shares_outstanding_current': 80},
               {'total_shares_outstanding_current': 100, 'float_shares_outstanding_current': 70}]:
        with tempfile.TemporaryDirectory() as folder:
            c = client(folder, {'EXAMPLE': tv})
            frame = pd.DataFrame([{'Ticker': 'EXAMPLE', 'Shares Outstanding': 90., 'Shares Float': 80.,
                                   'Float Source': 'TradingView float shares', 'Market Cap': 999.}])
            apply_current_share_basis(frame, c)
            assert frame.loc[0, 'Shares Outstanding'] == 90
            assert frame.loc[0, 'Market Cap'] == 999


def test_reviewed_class_and_quarter_denominator_remain_consistent():
    with tempfile.TemporaryDirectory() as folder:
        c = client(folder, {'EXAMPLE': {'total_shares_outstanding_current': 200,
                                      'float_shares_outstanding_current': 80}})
        frame = pd.DataFrame([{'Ticker': 'EXAMPLE', 'Shares Outstanding': 100., 'Shares Float': 80.,
                               'Shares Outstanding Source': 'SEC reviewed share classes',
                               'Float Denominator Shares': 95., 'Float Source': 'TradingView float shares'}])
        apply_current_share_basis(frame, c)
        assert frame.loc[0, 'Shares Outstanding'] == 100
        assert frame.loc[0, 'Float Denominator Shares'] == 95
        assert abs(frame.loc[0, 'Float %'] - 80 / 95 * 100) < 1e-9
        assert frame.loc[0, 'Float % Status'] == 'Valid'


def test_ownership_provenance_preserves_values_and_records_retrieval_not_report_date():
    frame = pd.DataFrame([{'Ticker': 'EXAMPLE', 'Insider Ownership': 12., 'Institutional Ownership': 110.,
                           'Shares Outstanding': 100.},
                          {'Ticker': 'UNKNOWN', 'Insider Ownership': 20., 'Institutional Ownership': np.nan}])
    cache = {'EXAMPLE': {'updated_at': '2026-10-01T18:00:00Z', 'data':
                        {'Insider Ownership': 12., 'Institutional Ownership': 110., 'Shares Outstanding': 100.}}}
    result = annotate_ownership_sources(frame, cache, {})
    assert result['Insider Ownership'].tolist() == [12, 20]
    assert result.loc[0, 'Institutional Ownership'] == 110  # not arbitrarily clamped
    assert result.loc[0, 'Insider Ownership Source'] == 'Yahoo'
    assert result.loc[0, 'Institutional Ownership Source'] == 'Yahoo'
    assert result.loc[0, 'Insider Ownership Retrieved At'] == '2026-10-01T18:00:00Z'
    assert 'report date unavailable' in result.loc[0, 'Insider Ownership Basis']
    assert 'unverified' in result.loc[1, 'Insider Ownership Source']
    assert result.loc[1, 'Institutional Ownership Source'] == 'Missing'


def test_actual_collector_cache_queue_rejects_changed_denominators():
    source = (ROOT / 'collectors/smcolab_extended.py').read_text()
    start = source.index('insider_cache = load_pickle_file')
    end = source.index('if fetch_jobs:', start)
    rows = [{'Yahoo Ticker': 'SAME', 'Insider Ownership': 10., 'Shares Outstanding': 100.},
            {'Yahoo Ticker': 'CHANGED', 'Insider Ownership': 10., 'Shares Outstanding': 200.},
            {'Yahoo Ticker': 'OLD_SCHEMA', 'Insider Ownership': 10., 'Shares Outstanding': 100.}]
    records = {r['Yahoo Ticker']: {'target_date': '2026-10-07', 'schema_version': 7,
                                  'input_basis': insider_input_basis(10, 100),
                                  'data': {'Yahoo Ticker': r['Yahoo Ticker'],
                                           'Insider Activity Flag': 'No Form 4 filings in lookback'}} for r in rows}
    records['OLD_SCHEMA']['schema_version'] = 6
    ns = {'result_df': pd.DataFrame(rows), 'load_pickle_file': lambda *args: records,
          'INSIDER_CACHE_FILE': None, 'TARGET_DATE_STR': '2026-10-07', 'pd': pd, 'np': np}
    exec(source[start:end], ns)
    assert [r['Yahoo Ticker'] for r in ns['insider_rows']] == ['SAME']
    assert [r[0] for r in ns['fetch_jobs']] == ['CHANGED', 'OLD_SCHEMA']


def test_saved_broad_provider_probe_preserves_working_fields_and_comparison_limits():
    sample = json.loads((ROOT / 'tests/fixtures/share_basis_comparison_2026-10-08.json').read_text())
    base = pd.DataFrame(sample['baseline'])
    raw = sample['provider']
    tv = {row['s'].split(':', 1)[1]: dict(zip(raw['columns'], row['d'])) for row in raw['data']}
    with tempfile.TemporaryDirectory() as folder:
        c = client(folder, tv)
        candidate = apply_current_share_basis(base.copy(), c)
        for field in sample['measured']['preserved_columns']:
            pd.testing.assert_series_equal(base[field], candidate[field])
        assert sum(record.get('Shares Outstanding', {}).get('used_candidate', False)
                   for record in c.fields.values()) == 286
        assert candidate['Float % Status'].value_counts().to_dict() == {
            'Valid': 288, 'Conflict: float exceeds shares outstanding': 1}
        benchmark = pd.DataFrame(sample['benchmark'])
        joined = benchmark[['Ticker', 'Float %']].merge(candidate[['Ticker', 'Float %']], on='Ticker', suffixes=('_fv', '_candidate'))
        reference = pd.to_numeric(joined['Float %_fv'].str.rstrip('%'), errors='coerce')
        values = pd.to_numeric(joined['Float %_candidate'], errors='coerce')
        valid = reference.notna() & values.notna()
        assert valid.sum() == 282
        # Record minority conflicts honestly, rather than asserting a false lock.
        assert (valid & ((values - reference).abs() <= .5)).sum() == 238
