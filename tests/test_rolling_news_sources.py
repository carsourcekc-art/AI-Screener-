"""Real combination contracts: dates, identity, daily rotation, and partial work."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import requests
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collectors.news_ledger import RollingNewsSources, verify_article

CUT = datetime(2026, 10, 13, 6, 0, tzinfo=timezone.utc)

class Response:
    def __init__(self, body, url): self.content, self.url = body, url
    def raise_for_status(self): pass


def article(url, title='Example Holdings announces results', date='2026-10-12T18:00:00Z', **fields):
    node = {'@type': 'NewsArticle', 'url': url, 'headline': title, 'datePublished': date}
    node.update(fields)
    return ('<html><head><link rel="canonical" href="'+url+'"><script type="application/ld+json">'+json.dumps(node)+
            '</script></head><body><h1>'+title+'</h1></body></html>').encode()


def feed(rows):
    return ('<rss><channel>'+''.join('<item><title>'+title+'</title><link>'+url+'</link><pubDate>'+date+'</pubDate></item>'
        for url, title, date in rows)+'</channel></rss>').encode()


def test_related_graph_and_modified_only_dates_do_not_pass():
    url = 'https://publisher.example/current'
    old = {'@type':'NewsArticle','url':url,'headline':'Example Holdings announces results','dateModified':'2026-10-12T18:00:00Z'}
    related = {'@type':'NewsArticle','url':'https://publisher.example/other','headline':'Other company','datePublished':'2026-10-12T18:00:00Z'}
    payload = ('<h1>Example Holdings announces results</h1><script type="application/ld+json">'+json.dumps({'@graph':[old,related]})+'</script>').encode()
    assert verify_article(payload,url,'EX','Example Holdings')[0] is None


def test_title_identity_wrong_company_naive_and_conflicting_dates_fail():
    url = 'https://publisher.example/a'
    assert verify_article(article(url,title='Peer company earnings'),url,'EX','Example Holdings')[0] is None
    assert verify_article(article(url,date='2026-10-12T18:00:00'),url,'EX','Example Holdings')[0] is None
    conflicting = article(url).replace(b'</head>', b'<meta property="article:published_time" content="2026-10-11T18:00:00Z"></head>')
    assert verify_article(conflicting,url,'EX','Example Holdings')[0] is None
    assert verify_article(article('https://publisher.example/related'),url,'EX','Example Holdings')[0] is None


def test_daily_ledger_keeps_stories_but_still_checks_new_adverse_release(tmp_path):
    rss = 'https://wire.example/rss'; a = 'https://wire.example/a'; b='https://wire.example/b'
    titles = ['Example Holdings announces results', 'Example Holdings announces financing']
    calls=[]
    def first(url, **kwargs):
        calls.append(url)
        return Response(feed([(a,titles[0],'Mon, 12 Oct 2026 18:00:00 GMT')]) if url==rss else article(a),url)
    source = RollingNewsSources(cache_dir=tmp_path, cutoff=CUT, getter=first, feeds=[('wire',rss)])
    result=source.items_for('EX','Example Holdings')
    assert result.status=='checked' and len(result.items)==1 and calls==[rss,a]
    assert source.items_for('EX','Example Holdings')==result and calls==[rss,a]
    calls.clear()
    def second(url, **kwargs):
        calls.append(url)
        return Response(feed([(b,titles[1],'Tue, 13 Oct 2026 05:00:00 GMT')]) if url==rss else article(b,title=titles[1],date='2026-10-13T05:00:00Z'),url)
    second_source = RollingNewsSources(cache_dir=tmp_path, cutoff=CUT, getter=second, feeds=[('wire',rss)])
    result=second_source.items_for('EX','Example Holdings')
    assert len(result.items)==2 and result.items[0]['content']['title']==titles[1]
    assert calls==[rss,b] # Cached known article does not skip fresh discovery.
    data=json.loads((tmp_path/'rolling_news_v1.json').read_text())
    assert len(data['stories'])==2 and all(row['first_observed'] for row in data['stories'].values())


def test_feed_timestamp_cannot_make_old_original_article_fresh(tmp_path):
    rss='https://wire.example/rss'; url='https://wire.example/a'
    def getter(current, **kwargs):
        return Response(feed([(url,'Example Holdings results','Mon, 12 Oct 2026 18:00:00 GMT')]) if current==rss
            else article(url,title='Example Holdings results',date='2026-02-24T01:58:13Z',dateModified='2026-10-12T18:00:00Z'),current)
    result=RollingNewsSources(cache_dir=tmp_path,cutoff=CUT,getter=getter,feeds=[('wire',rss)]).items_for('EX','Example Holdings')
    assert not result.items and result.status=='no_match'


def test_issuer_html_index_and_persistent_registry(tmp_path):
    home='https://issuer.example/'; ir='https://investor.issuer.example/news/'; url='https://investor.issuer.example/press-releases/detail/42/results'
    payloads={home:('<a href="'+ir+'">Investor relations</a>').encode(),
              ir:('<a href="'+url+'">Quarterly results announced</a>').encode(),
              url:article(url,title='Quarterly results announced')}
    calls=[]
    def getter(current, **kwargs): calls.append(current); return Response(payloads[current],current)
    result=RollingNewsSources(cache_dir=tmp_path,cutoff=CUT,getter=getter,feeds=[]).items_for('EX','Example Holdings',home)
    assert len(result.items)==1 and result.status=='checked' and calls==[home,ir,url]
    assert json.loads((tmp_path/'rolling_news_v1.json').read_text())['endpoints'][home]


def test_source_failure_does_not_delete_cached_news_or_claim_complete(tmp_path):
    rss='https://wire.example/rss'; url='https://wire.example/a'
    def getter(current, **kwargs):
        return Response(feed([(url,'Example Holdings results','Mon, 12 Oct 2026 18:00:00 GMT')]) if current==rss else article(url),current)
    RollingNewsSources(cache_dir=tmp_path,cutoff=CUT,getter=getter,feeds=[('wire',rss)]).items_for('EX','Example Holdings')
    def failure(current, **kwargs): raise requests.Timeout('blocked')
    result=RollingNewsSources(cache_dir=tmp_path,cutoff=CUT,getter=failure,feeds=[('wire',rss)]).items_for('EX','Example Holdings')
    assert len(result.items)==1 and result.status=='error' and result.failures==('wire',)


def test_budget_exhaustion_explicit_for_all_remaining_issuers(tmp_path):
    rss='https://wire.example/rss'; url='https://wire.example/a'
    def getter(current, **kwargs): return Response(feed([(url,'Example Holdings results','Mon, 12 Oct 2026 18:00:00 GMT')]),current)
    source=RollingNewsSources(cache_dir=tmp_path,cutoff=CUT,getter=getter,feeds=[('wire',rss)],request_budget=1)
    first=source.items_for('EX','Example Holdings')
    second=source.items_for('NEXT','Next Holdings','https://next.example/')
    assert first.status=='partial' and first.pending==1 and not first.items
    assert second.status=='partial' and second.pending>=1 and not second.items
    third=source.items_for('THIRD','Third Holdings')
    assert third.status=='partial' and third.pending>=1


def test_history_retains_all_eligible_stories_and_excludes_future_dates(tmp_path):
    rss='https://wire.example/rss'
    dates=['2026-10-09T12:00:00Z','2026-10-10T12:00:00Z','2026-10-11T12:00:00Z','2026-10-12T12:00:00Z','2026-10-14T12:00:00Z']
    rows=[('https://wire.example/'+str(i),'Example Holdings release '+str(i),'Mon, 12 Oct 2026 18:00:00 GMT') for i in range(5)]
    def getter(current, **kwargs):
        body=feed(rows) if current==rss else article(current,title=rows[int(current.rsplit('/',1)[1])][1],date=dates[int(current.rsplit('/',1)[1])])
        return Response(body,current)
    result=RollingNewsSources(cache_dir=tmp_path,cutoff=CUT,getter=getter,feeds=[('wire',rss)]).items_for('EX','Example Holdings')
    assert len(result.items)==4 and [row['content']['pubDate'][:10] for row in result.items]==['2026-10-12','2026-10-11','2026-10-10','2026-10-09']
    assert 'Future article excluded' in result.failures



def test_keyless_shared_feed_runs_before_keyed_provider_discovery(tmp_path):
    events = []
    feed_url = 'https://wire.example/rss'

    def getter(url, **kwargs):
        events.append('public_feed')
        return Response(b'<rss><channel></channel></rss>', url)

    def discovery():
        events.append('keyed_provider')
        return {'items': [], 'successes': [], 'failures': [], 'pending': 0}

    source = RollingNewsSources(
        cache_dir=tmp_path, cutoff=CUT, getter=getter,
        feeds=[('wire', feed_url)], discovery=discovery,
    )
    source._load_shared()

    assert events == ['public_feed', 'keyed_provider']
