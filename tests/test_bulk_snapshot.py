import gzip
import json
from types import SimpleNamespace

import pandas as pd
import pytest

from screener.bulk_snapshot import (collect_snapshot, discovery_record,
    save_snapshot, shared_data_contract, BASIC_COLUMNS)
from screener.profiles import load_settings
from screener.research import discovery_values


COLUMNS = ['name', 'is_primary', 'time', 'currency']


def profile():
    return {'exchanges': ['NASDAQ', 'NYSE'], 'min_market_cap': 100, 'max_market_cap': 1000,
            'min_price': 2, 'min_average_volume': 100}


def row(ticker='AAA', **extra):
    values = {'name': ticker, 'is_primary': True, 'time': 1793386800,
              'currency': 'USD', 'description': ticker + ' Company', 'country': 'United States',
              'exchange': 'NASDAQ', 'type': 'stock', 'close': 3, 'open': 2.9,
              'high': 3.2, 'low': 2.8, 'volume': 2000, 'change': 1,
              'market_cap_basic': 500, 'average_volume_90d_calc': 200}
    values.update(extra)
    columns = list(dict.fromkeys(COLUMNS + BASIC_COLUMNS))
    return {'s': 'NASDAQ:' + ticker, 'd': [values.get(name) for name in columns]}


class Client:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.payloads = []

    def request(self, url, *, payload, name):
        self.payloads.append(payload)
        reply = next(self.replies)
        return (reply, {'fetched_at': '2026-10-31T18:00:00Z'}) if reply is not None else None


def test_bounded_snapshot_saves_raw_before_numeric_filter(tmp_path):
    client = Client([{'totalCount': 2, 'data': [row(), row('BBB', close=1)]}])
    snapshot = collect_snapshot(client, COLUMNS)
    record = discovery_record(snapshot, profile(), '2026-10-30')
    assert record['reported_total'] == 1
    assert record['snapshot_rows_before_numeric_filters'] == 2
    assert record['snapshot_exclusions'] == {'min_price': 1}
    assert record['request_report']['provider'] == 'TradingView'
    destination = tmp_path / 'snapshot.json.gz'
    save_snapshot(destination, snapshot)
    with gzip.open(destination, 'rt') as handle:
        assert len(json.load(handle)['rows']) == 2
    assert client.payloads[0]['filter'][0]['left'] == 'is_primary'


@pytest.mark.parametrize('second', [
    {'totalCount': 3, 'data': [row('BBB')]},
    {'totalCount': 2, 'data': [row()]},
    {'totalCount': 2, 'data': []}, None])
def test_failed_or_changing_pages_never_return_partial_snapshot(second):
    client = Client([{'totalCount': 2, 'data': [row()]}, second])
    with pytest.raises(ValueError):
        collect_snapshot(client, COLUMNS, page_size=1)
    assert client.snapshot_request_count == 2


def test_bad_identity_country_currency_do_not_become_selected_quotes():
    client = Client([{'totalCount': 4, 'data': [row(), row('BBB', country=None),
                      row('CCC', currency='CAD'), row('DDD', name='OTHER')]}])
    snapshot = collect_snapshot(client, COLUMNS)
    record = discovery_record(snapshot, profile(), '2026-10-30')
    assert [q['symbol'] for q in record['quotes']] == ['AAA']
    assert sum(record['snapshot_exclusions'].values()) == 3


@pytest.mark.parametrize('timestamp', [1, None, 999999999999999])
def test_quote_date_rejects_old_missing_future_quote(timestamp):
    snapshot = collect_snapshot(Client([{'totalCount': 1, 'data': [row(time=timestamp)]}]), COLUMNS)
    with pytest.raises(ValueError, match='quote'):
        discovery_record(snapshot, profile(), '2026-10-30')


def test_unknown_provider_rejected_and_long_profile_inactive(tmp_path):
    source = json.load(open('config/research.json'))
    source['collection']['discovery_provider'] = 'unlimited'
    path = tmp_path / 'config.json'
    path.write_text(json.dumps(source))
    with pytest.raises(ValueError):
        load_settings(path)
    source['collection'].pop('discovery_provider')
    path.write_text(json.dumps(source))
    settings = load_settings(path)
    assert settings['discovery_provider'] == 'yahoo'
    contract = shared_data_contract(settings)
    assert contract['profiles']['long_hold'] == {'enabled': False, 'filters': None, 'output': None}
    assert contract['collection_scope']['min_price'] is None
    assert contract['discovery_filters']['min_price'] == 2


@pytest.mark.parametrize('provider, fails', [('tradingview', False), ('tradingview', True), ('yahoo', False)])
def test_discovery_entry_selects_optional_route_and_yahoo_fallback(tmp_path, monkeypatch, provider, fails):
    import importlib.util
    import sys
    import types
    import screener.bulk_snapshot as bulk
    spec = importlib.util.spec_from_file_location('test_optional_discovery', 'scripts/compact_discovery.py')
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    config = json.load(open('config/research.json'))
    config['collection']['discovery_provider'] = provider
    config_path = tmp_path / 'settings.json'
    config_path.write_text(json.dumps(config))
    output = tmp_path / 'discovery.json'
    monkeypatch.setattr(sys, 'argv', ['compact_discovery.py', '--session', '2026-10-30',
        '--settings', str(config_path), '--output', str(output)])
    fake_yahoo = types.ModuleType('yfinance')
    fake_yahoo.EquityQuery = object
    monkeypatch.setitem(sys.modules, 'yfinance', fake_yahoo)
    monkeypatch.setattr(script, 'PacedYahooClient', lambda *a: SimpleNamespace(
        screen=None, gate=SimpleNamespace(report=lambda: {'requests': 1})))
    monkeypatch.setattr(script, 'build_first_pass_query', lambda *a: None)
    calls = []
    def scanner(*a):
        calls.append('TradingView')
        if fails:
            raise ValueError('fixture source failure')
        # Real configured filters require a larger cap and volume.
        return collect_snapshot(Client([{'totalCount': 1, 'data': [row(
            market_cap_basic=500000000, average_volume_90d_calc=200000)]}]), COLUMNS)
    monkeypatch.setattr(bulk, 'collect_snapshot', scanner)
    def yahoo(*a):
        calls.append('Yahoo')
        output.write_text(json.dumps({'reported_total': 1, 'initial_reported_total': 1,
            'one_row_drift': False, 'duplicates_skipped': 0}))
        return [{'symbol': 'YAHOO', 'exchange': 'NMS'}]
    monkeypatch.setattr(script, 'consistent_quotes', yahoo)
    script.main()
    saved = json.loads(output.read_text())
    expected = ['Yahoo'] if provider == 'yahoo' else ['TradingView', 'Yahoo'] if fails else ['TradingView']
    assert calls == expected
    assert saved['status'] == 'COMPLETE'
    assert (tmp_path / 'shared_data_contract.json').exists()
    if provider == 'tradingview':
        report = json.loads((tmp_path / 'bulk_discovery_report.json').read_text())
        assert report['fallback_used'] == fails
    if provider == 'tradingview' and not fails:
        assert saved['source'].startswith('TradingView')
        assert (tmp_path / 'tradingview_snapshot.json.gz').exists()


def test_default_discovery_setting_preserves_legacy_cache_identity():
    from screener.profiles import cache_identity
    settings = load_settings('config/research.json')
    legacy = dict(settings)
    legacy.pop('discovery_provider')
    assert cache_identity(settings, False) == cache_identity(legacy, False)
    optional = dict(settings, discovery_provider='tradingview')
    assert cache_identity(optional, False) != cache_identity(legacy, False)


def test_transport_counts_http_attempts_without_counting_budget_skips(tmp_path):
    import importlib.util
    import time
    spec = importlib.util.spec_from_file_location('test_field_transport', 'collectors/field_enrichment.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    class Response:
        status_code = 200
        def raise_for_status(self):
            pass
        def json(self):
            return {'data': []}
    class HTTP:
        def __init__(self):
            self.calls = 0
        def request(self, *a, **kwargs):
            self.calls += 1
            return Response()
    http = HTTP()
    client = module.TestedEnrichment('2026-10-30', '2026-10-31T03:59:59Z',
        tmp_path / 'cache', tmp_path / 'evidence', session=http)
    assert client.request('https://example.invalid', name='fixture') is not None
    assert client.request_attempts == http.calls == 1
    client.deadline = time.monotonic() - 1
    assert client.request('https://example.invalid', name='skipped') is None
    assert client.request_attempts == http.calls == 1
