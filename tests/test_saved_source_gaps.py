import gzip
import importlib.util
import json
from pathlib import Path

import pandas as pd

from screener.research import add_trade_count_fields


def test_trade_counts_require_accepted_same_session_integer_and_preserve_existing(tmp_path):
    path = tmp_path / 'bars.gz'
    bars = {t: {'bar': {'t': '2026-10-30T04:00:00Z', 'n': n}}
            for t, n in [('OK', 12), ('ZERO', 0), ('REJECT', 30), ('BAD', 1.5), ('BOOL', True), ('OLD', 8), ('KEEP', 22)]}
    bars['OLD']['bar']['t'] = '2026-10-29T04:00:00Z'
    payload = {'source': 'Alpaca historical SIP', 'session': '2026-10-30', 'bars': bars}
    with gzip.open(path, 'wt') as f:
        json.dump(payload, f)
    frame = pd.DataFrame({'Ticker': list(bars), 'Trades': [None] * 6 + [99]})
    out = add_trade_count_fields(frame, path, set(bars) - {'REJECT'}, '2026-10-30').set_index('Ticker')
    assert out.loc['OK', 'Trades'] == 12
    assert out.loc['ZERO', 'Trades'] == 0
    assert out.loc['KEEP', 'Trades'] == 99
    assert out.loc[['REJECT', 'BAD', 'BOOL', 'OLD'], 'Trades'].isna().all()
    assert out.loc['OK', 'Trades Source'] == 'Alpaca historical SIP daily_bar.n'
    assert add_trade_count_fields(frame, path, bars, '2026-10-29')['Trades'].notna().sum() == 1


def test_unvisited_news_does_not_require_price_history_or_gpt(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('extras_gap_test', Path(__file__).resolve().parents[1] / 'scripts/enrich_research.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv('SCREENER_GPT_RESEARCH_ENABLED', '0')
    monkeypatch.setenv('SCREENER_SKIP_GEMINI', '1')
    frame = pd.DataFrame({'Ticker': ['HAVE', 'TRIED', 'SKIPPED'], 'Price': [10, 20, 30],
                          'News Title': ['Have story', '', ''], 'News Keyless Status': ['partial', 'partial', None],
                          'Price History Status': ['COLLECTED', 'COLLECTED', 'NOT_COLLECTED']})
    calls, checkpoints = [], []
    def news(value, **kw):
        calls.append(value['Ticker'].tolist())
        assert kw['include_all_rows'] is True and kw['request_limit'] == 60
        assert kw['cache_dir'] == tmp_path / 'unvisited_source_news'
        result = value.assign(**{'News Title': 'Skipped company announcement', 'News Keyless Status': 'partial'})
        kw['on_checkpoint'](result)
        return result, {'visited': 1}
    def fail(*a, **kw):
        raise RuntimeError('offline stub')
    out, report = mod.enrich(frame, session='2026-10-30', cutoff=pd.Timestamp('2026-10-31T02:15:00Z'),
        destination=tmp_path, cache_dir=tmp_path / 'cache', settings={},
        on_checkpoint=lambda value: checkpoints.append(value.copy()),
        benchmark_fetcher=fail, web_enricher=fail, digest_enricher=fail, news_enricher=news)
    assert calls == [['SKIPPED']]
    assert all(len(value) == 3 for value in checkpoints)
    assert out.set_index('Ticker').loc['HAVE', 'News Title'] == 'Have story'
    assert out.set_index('Ticker').loc['SKIPPED', 'News Title'] == 'Skipped company announcement'
    assert out['Price'].sum() == 60
    assert report['stages']['web_supplement'] == 'SKIPPED_BY_REQUEST'
