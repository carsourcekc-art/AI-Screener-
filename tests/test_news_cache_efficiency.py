"""Offline regressions for original-date cache reuse and digest batching."""
from datetime import datetime, timedelta, timezone
import importlib.util
import csv
from pathlib import Path
import sys
import types
from unittest.mock import patch
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from collectors.news_ledger import RollingNewsSources


class Response:
    def __init__(self, body, url):
        self.content, self.url = body, url
    def raise_for_status(self):
        pass


def article(url, title, date):
    node = {"@type": "NewsArticle", "url": url, "headline": title,
            "datePublished": date}
    body = (f'<html><head><link rel="canonical" href="{url}">'
            f'<script type="application/ld+json">{json.dumps(node)}</script>'
            f'</head><body><h1>{title}</h1></body></html>')
    return body.encode()


def feed(rows):
    entries = "".join(
        f"<item><title>{title}</title><link>{url}</link><pubDate>{date}</pubDate></item>"
        for url, title, date in rows)
    return f"<rss><channel>{entries}</channel></rss>".encode()

def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_cached_verified_story_rebuckets_from_original_publication_date(tmp_path):
    feed_url = "https://wire.example/rss"
    story_url = "https://wire.example/results"
    first_cutoff = datetime(2026, 10, 13, 6, tzinfo=timezone.utc)
    later_cutoff = first_cutoff + timedelta(days=8)

    def first_getter(url, **kwargs):
        if url == feed_url:
            return Response(feed([(story_url, "Example Holdings results",
                                  "Thu, 1 Oct 2026 12:00:00 GMT")]), url)
        return Response(article(story_url, title="Example Holdings results",
                                date="2026-10-01T12:00:00Z"), url)

    first = RollingNewsSources(cache_dir=tmp_path, cutoff=first_cutoff,
                               getter=first_getter, feeds=[("wire", feed_url)])
    assert len(first.items_for("EX", "Example Holdings").items) == 1

    calls = []
    def later_getter(url, **kwargs):
        calls.append(url)
        return Response(b"<rss><channel></channel></rss>", url)

    later = RollingNewsSources(cache_dir=tmp_path, cutoff=later_cutoff,
                               getter=later_getter, feeds=[("wire", feed_url)])
    result = later.items_for("EX", "Example Holdings")
    assert len(result.items) == 1
    assert result.items[0]["content"]["pubDate"].startswith("2026-10-01")
    assert calls == [feed_url]  # Fresh discovery ran; cached story page was not refetched.
    assert result.status == "checked"

    expired = RollingNewsSources(cache_dir=tmp_path,
        cutoff=later_cutoff + timedelta(days=22), getter=later_getter,
        feeds=[("wire", feed_url)])
    assert not expired.items_for("EX", "Example Holdings").items


def test_finish_batches_use_adapter_ticker_limit_capped_at_40(tmp_path):
    script = ROOT / "scripts" / "finish_full_screener_run.py"
    spec = importlib.util.spec_from_file_location("digest_batch_finish", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    stage = tmp_path
    rows = [{"Ticker": f"T{i}", "Daily Digest": "", "News Title": f"Headline {i}",
             "News URL": f"https://news.example/{i}",
             "News Published At": "2026-10-15T12:00:00Z"} for i in range(41)]
    for filename in ("extended_chatgpt_reviewed.csv", "screener_chatgpt_reviewed.csv"):
        write_csv(stage / filename, rows)

    calls = []
    fake = types.ModuleType("screener.news_digest")
    fake.MAX_GEMINI_TICKERS = 80  # Wrapper must still enforce its 40-ticker cap.
    def enrich(frame, **kwargs):
        calls.append(list(frame["Ticker"]))
        result = frame.copy()
        result["Daily Digest"] = result["Ticker"].map(lambda ticker: f"Digest [{ticker}-1]")
        result["Daily Digest AI Status"] = "OK"
        return result
    fake.enrich_news_frame = enrich
    with patch.dict("os.environ", {"GEMINI_API_KEY": "offline-key",
                                   "SCREENER_SKIP_GEMINI": ""}), \
         patch.dict(sys.modules, {"screener.news_digest": fake}):
        result = module.gemini_followup(stage, "2026-10-18T00:00:00-04:00",
                                        {row["Ticker"] for row in rows})

    assert [len(batch) for batch in calls] == [40, 1]
    assert result["new_digests"] == 41


def test_durable_news_survives_runner_cache_loss(tmp_path, monkeypatch):
    durable = tmp_path / 'state' / 'rolling_news_v1.json'
    monkeypatch.setenv('SCREENER_NEWS_LEDGER_PATH', str(durable))
    cutoff = datetime(2026, 10, 20, tzinfo=timezone.utc)
    first = RollingNewsSources(cache_dir=tmp_path / 'cache1', cutoff=cutoff, feeds=())
    first.state['stories']['https://example.com/news'] = {'publication_verified': True,
        'symbols': ['EX'], 'content': {'title': 'Example results', 'pubDate': '2026-10-15T12:00:00Z',
                                    'canonicalUrl': {'url': 'https://example.com/news'}}}
    first._save()
    second = RollingNewsSources(cache_dir=tmp_path / 'cache2', cutoff=cutoff, feeds=())
    assert len(second.items_for('EX', 'Example Holdings').items) == 1
    assert durable.exists()


def test_api_receipts_merge_local_and_durable_and_keep_response_duplicates(tmp_path, monkeypatch):
    durable = tmp_path / 'state' / 'rolling_news_v1.json'
    cache = tmp_path / 'cache'; cache.mkdir()
    monkeypatch.setenv('SCREENER_NEWS_LEDGER_PATH', str(durable))
    row = {'provider': 'finnhub', 'request_id': 'run:req-1', 'receipt_id': 'run:req-1:1',
           'metadata': {'title': 'Same headline'}}
    duplicate = {'provider': 'finnhub', 'request_id': 'run:req-1', 'receipt_id': 'run:req-1:2',
                 'metadata': {'title': 'Same headline'}}
    durable.parent.mkdir(parents=True)
    durable.write_text(json.dumps({'version': 2, 'stories': {}, 'endpoints': {}, 'observed': {},
                                   'api_records': [row, duplicate]}))
    stale_local = {'version': 2, 'stories': {}, 'endpoints': {}, 'observed': {},
                   'api_records': [row, {'receipt_id': 'run:req-2:1', 'metadata': {'title': 'Local'}}]}
    (cache / 'rolling_news_v1.json').write_text(json.dumps(stale_local))
    source = RollingNewsSources(cache_dir=cache, cutoff=datetime(2026, 10, 20, tzinfo=timezone.utc), feeds=())
    assert {item['receipt_id'] for item in source.state['api_records']} == {
        'run:req-1:1', 'run:req-1:2', 'run:req-2:1'}
    source._save()
    persisted = json.loads(durable.read_text())
    assert len(persisted['api_records']) == 3


def test_only_accepted_reviewed_news_enters_future_cache(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('cache_finish', ROOT / 'scripts/finish_full_screener_run.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    stage = tmp_path / 'reviewed'; stage.mkdir()
    rows = [{'Ticker': 'EX', 'News Title': 'Example Holdings results',
             'News URL': 'https://publisher.example/ex', 'News Published At': '2026-10-15T12:00:00Z'},
            {'Ticker': 'BAD', 'News Title': 'Unaccepted candidate',
             'News URL': 'https://publisher.example/bad', 'News Published At': '2026-10-15T12:00:00Z'}]
    write_csv(stage / 'extended_chatgpt_reviewed.csv', rows)
    (stage / 'extended_chatgpt_reviewed.report.json').write_text(json.dumps({'applied': [
        {'ticker': 'EX', 'field': 'News Title', 'source': 'https://publisher.example/ex'}]}))
    monkeypatch.setenv('SCREENER_NEWS_LEDGER_PATH', str(tmp_path / 'state' / 'news.json'))
    assert module.cache_accepted_news(stage, '2026-10-18T00:00:00-04:00', cache_dir=tmp_path / 'cache') == 1
    state = json.loads((tmp_path / 'state' / 'news.json').read_text())
    assert list(state['stories']) == ['https://publisher.example/ex']
