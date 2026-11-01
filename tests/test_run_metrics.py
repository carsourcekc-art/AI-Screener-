"""Regression checks for reporting that must not break a source run."""
import csv
import json
from unittest.mock import patch

from screener import compact
from screener.run_metrics import build_run_summary


def write_csv(path, rows):
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_stage_transitions_and_parent_finish(tmp_path, monkeypatch):
    report = tmp_path / 'stages.json'
    checkpoint = tmp_path / 'progress.json'
    monkeypatch.setenv('SCREENER_STAGE_REPORT_PATH', str(report))
    monkeypatch.setattr(compact, '_COMPACT_ACTIVE_STAGE', None)
    monkeypatch.setattr(compact, '_COMPACT_STAGE_HISTORY', [])
    with patch.object(compact.signal, 'signal'), patch.object(compact.signal, 'setitimer'):
        compact.mark_stage('prices', 60, checkpoint)
        compact.mark_stage('news', 60, checkpoint)
    compact.finish_stage_report(report, status='INTERRUPTED')
    saved = json.loads(report.read_text())
    assert [x['stage'] for x in saved['stages']] == ['prices', 'news']
    assert saved['stages'][1]['status'] == 'INTERRUPTED'
    assert saved['current_stage'] is None
    assert 'started_monotonic' not in report.read_text()
    assert all(x['duration_seconds'] >= 0 for x in saved['stages'])


def test_optional_timing_file_cannot_block_stage(tmp_path, monkeypatch):
    monkeypatch.setenv('SCREENER_STAGE_REPORT_PATH', str(tmp_path / 'report'))
    monkeypatch.setattr(compact, '_COMPACT_ACTIVE_STAGE', None)
    monkeypatch.setattr(compact, '_COMPACT_STAGE_HISTORY', [])
    real = compact.atomic_json
    def save(path, value):
        if str(path).endswith('report'):
            raise OSError('disk problem in optional report')
        return real(path, value)
    with patch.object(compact.signal, 'signal'), patch.object(compact.signal, 'setitimer'), patch.object(compact, 'atomic_json', side_effect=save):
        compact.mark_stage('prices', 60, tmp_path / 'checkpoint')
    assert json.loads((tmp_path / 'checkpoint').read_text())['stage'] == 'prices'


def test_metrics_separate_cache_additions_and_receipted_fills(tmp_path):
    write_csv(tmp_path / 'selected_basic.csv', [{'Ticker': 'ABC', 'Price': '0'}])
    write_csv(tmp_path / 'extended.csv', [{'Ticker': 'ABC', 'Price': '0', 'Shares Float': '100', 'Financial Detail Cache Status': 'CACHE_MISS'}])
    folder = tmp_path / 'financial_apis'
    folder.mkdir()
    receipt = {'fills': [{'ticker': 'ABC', 'field': 'Shares Float', 'value': 100, 'provider': 'one'}, {'ticker': 'ABC', 'field': 'Shares Float', 'value': 100, 'provider': 'two'}]}
    (folder / 'priority_api_report.json').write_text(json.dumps(receipt))
    summary = build_run_summary(tmp_path, {'run_id': '123', 'discovery_requests': {'requests': 2}, 'collection': {'yahoo_request_report': {'requests': 3}}})
    assert summary['field_counts']['Price']['populated'] == 1
    assert summary['field_counts']['Price']['newly_populated_since_basic_snapshot'] == 0
    assert summary['field_counts']['Shares Float']['accepted_new_fills_in_provider_receipts'] == 1
    assert summary['cache_usage']['fields']['Financial Detail Cache Status']['rows_marked_cached_or_reused'] == 0
    assert summary['provider_usage']['known_requests_lower_bound'] == 5
    assert summary['provider_usage']['total_status'] == 'PARTIAL_TOTAL'


def test_metrics_failure_cannot_break_csv_delivery(tmp_path):
    from screener.run_metrics import save_run_summary
    (tmp_path / 'screener.csv').write_text('Ticker\nABC\n')
    with patch('screener.run_metrics.build_run_summary', side_effect=ValueError('broken report')):
        report = save_run_summary(tmp_path, {})
    assert report['status'] == 'REPORT_FAILED'
    assert (tmp_path / 'screener.csv').read_text() == 'Ticker\nABC\n'


def test_optional_discovery_counts_each_provider_once(tmp_path):
    write_csv(tmp_path / 'extended.csv', [{'Ticker': 'ABC', 'Price': '2'}])
    (tmp_path / 'bulk_discovery_report.json').write_text(json.dumps({'provider': 'TradingView', 'requests': 2, 'fallback_used': False}))
    summary = build_run_summary(tmp_path, {'discovery_requests': {'provider': 'TradingView', 'requests': 2}})
    assert summary['provider_usage']['known_requests_lower_bound'] == 2
    (tmp_path / 'bulk_discovery_report.json').write_text(json.dumps({'provider': 'TradingView', 'requests': 2, 'fallback_used': True}))
    summary = build_run_summary(tmp_path, {'discovery_requests': {'requests': 13}})
    assert summary['provider_usage']['known_requests_lower_bound'] == 15


def test_shared_news_transport_is_not_added_twice_and_includes_unvisited_rows(tmp_path):
    write_csv(tmp_path / 'extended.csv', [{'Ticker': 'ABC', 'Price': '2'}])
    (tmp_path / 'keyed_news_discovery_report.json').write_text(json.dumps(
        {'providers': {'finnhub': {'requests': 5, 'http_statuses': [200] * 5}}}))
    (tmp_path / 'keyless_news_report.json').write_text(json.dumps(
        {'http': {'requests': 12, 'http_errors': 2}}))
    sub = tmp_path / 'unvisited_source_news'
    sub.mkdir()
    (sub / 'keyed_news_discovery_report.json').write_text(json.dumps(
        {'providers': {'alpaca': {'requests': 1, 'http_statuses': [200]}}}))
    (tmp_path / 'extras_report.json').write_text(json.dumps(
        {'stages': {'unvisited_source_news': {'http': {'requests': 3}}}}))
    (tmp_path / 'tested_sources_report.json').write_text(json.dumps(
        {'providers': {'TradingView scanner': {'requests': 1, 'http_statuses': [200]}}}))
    report = build_run_summary(tmp_path, {})['provider_usage']
    assert report['known_requests_lower_bound'] == 16
    children = [row for row in report['sources'] if row['provider'] in {'finnhub', 'alpaca'}]
    assert len(children) == 2
    assert all(row['counted_in_total'] is False for row in children)


def test_news_attempts_are_counted_when_transport_receipt_is_absent(tmp_path):
    (tmp_path / 'keyed_news_discovery_report.json').write_text(json.dumps(
        {'providers': {'finnhub': {'requests': 2, 'http_statuses': [200, 200]}}}))
    report = build_run_summary(tmp_path, {})['provider_usage']
    assert report['known_requests_lower_bound'] == 2
