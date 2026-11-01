"""Fresh test inputs stay isolated while quotas and ordinary caches survive."""
import importlib.util
import json
from pathlib import Path
import sys

import pandas as pd
import pytest

from screener.source_cache import source_cache_paths, fresh_source_option


ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fresh_collection_environment_ignores_old_data_and_keeps_quota_ledger(tmp_path, monkeypatch):
    module = load_script('run_research')
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    monkeypatch.setattr(module, 'latest_completed_session', lambda: pd.Timestamp('2026-10-30'))
    monkeypatch.setattr(module, 'target_branch', lambda: 'working')
    monkeypatch.setenv('GITHUB_RUN_ID', '123')
    monkeypatch.setattr(sys, 'argv', ['run_research.py', '--target', '25', '--fresh-sources'])
    (tmp_path / 'config').mkdir()
    (tmp_path / 'config/research.json').write_text('{}')
    (tmp_path / 'docs/reference').mkdir(parents=True)
    (tmp_path / 'docs/reference/research_export_schema.json').write_text('{}')
    old = tmp_path / '.cache/compact'
    old.mkdir(parents=True)
    (old / 'old.json').write_text('old market data')
    state = tmp_path / 'state'
    state.mkdir()
    (state / 'rolling_news_v1.json').write_text('old news')
    (state / 'news_api_usage.json').write_text('quota history')
    def stop_before_network(*a, **kw):
        env = kw['env']
        cache, news, usage = source_cache_paths(tmp_path, '123', True)
        assert env['SCREENER_CACHE_DIR'] == str(cache)
        assert env['SCREENER_NEWS_LEDGER_PATH'] == str(news)
        assert env['SCREENER_PROVIDER_USAGE_PATH'] == str(usage)
        assert list(cache.iterdir()) == []
        assert not news.exists()
        assert usage.read_text() == 'quota history'
        raise RuntimeError('offline stop before source calls')
    monkeypatch.setattr(module, 'run_supervised', stop_before_network)
    with pytest.raises(RuntimeError, match='offline stop'):
        module.main()
    report = json.loads((tmp_path / 'outputs/research/2026-10-30/123/health.json').read_text())
    assert report['source_cache']['mode'] == 'FRESH_SOURCES'
    assert report['source_cache']['provider_limits_reset'] is False
    assert (old / 'old.json').read_text() == 'old market data'
    assert (state / 'rolling_news_v1.json').read_text() == 'old news'


def test_preserver_archives_fresh_news_instead_of_old_global_news(tmp_path):
    module = load_script('preserve_research_outputs')
    output = tmp_path / 'outputs/research/2026-10-30/123'
    output.mkdir(parents=True)
    (output / 'screener.csv').write_text('Ticker\nGRC\n')
    (output / 'health.json').write_text(json.dumps({'source_cache': {'mode': 'FRESH_SOURCES'}}))
    cache, news, usage = source_cache_paths(tmp_path, '123', True)
    cache.mkdir(parents=True)
    news.write_text('{"source": "fresh"}')
    usage.parent.mkdir(parents=True)
    usage.write_text('{"used": 5}')
    (usage.parent / 'rolling_news_v1.json').write_text('{"source": "old"}')
    module.preserve(tmp_path, '123')
    assert json.loads((output / 'rolling_news_v1.json').read_text())['source'] == 'fresh'
    assert json.loads((output / 'news_api_usage.json').read_text())['used'] == 5
    assert json.loads((usage.parent / 'rolling_news_v1.json').read_text())['source'] == 'old'


def test_request_route_accepts_and_forwards_only_boolean_fresh_flag(monkeypatch):
    module = load_script('source_screener_request')
    request = dict(enabled=True, action='collect', authorization='new_collection',
                   request_id='fresh-check', target=25, fresh_sources=True)
    path = 'outputs/research/source_requests/fresh-check.json'
    assert module.validate_request(path, request)['fresh_sources'] is True
    with pytest.raises(ValueError):
        module.validate_request(path, dict(request, fresh_sources='true'))
    request['_new'] = True
    monkeypatch.setattr(module, 'PREPARED', type('Prepared', (), {
        'read_text': lambda self: json.dumps(request)})())
    runs = iter([None, {'id': 123, 'html_url': 'https://example.com/run'}])
    monkeypatch.setattr(module, 'find_run', lambda r: next(runs))
    monkeypatch.setattr(module, 'read_current_state', lambda: {})
    calls = []
    monkeypatch.setattr(module, 'api', lambda *a: calls.append(a))
    monkeypatch.setattr(module, 'write_result', lambda *a, **k: None)
    module.dispatch()
    assert calls[0][2]['inputs']['fresh_sources'] == 'true'


def test_cache_option_and_paths_reject_invalid_values(tmp_path):
    assert fresh_source_option('true') is True
    assert fresh_source_option('false') is False
    with pytest.raises(ValueError):
        fresh_source_option('sometimes')
    with pytest.raises(ValueError):
        source_cache_paths(tmp_path, '../123', True)
