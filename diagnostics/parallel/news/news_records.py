"""Bounded news normalization and verified issuer-RSS fallback; no AI/API signup."""
import argparse
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import json
import re
import time
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

# Only verified issuer feed is enabled. Extend after testing each feed.
ISSUER_FEEDS = {
 'MRVI': {'url': 'https://investors.maravai.com/news-events/press-releases/rss',
          'hosts': ['investors.maravai.com'],
          'aliases': ['maravai', 'trilink', 'cleancap', 'cygnus', 'glen research', 'alphazyme']},
}

def timestamp(value):
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, AttributeError):
        try: dt = parsedate_to_datetime(value)
        except (ValueError, TypeError): return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else None

def clean(value):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', ' ', value or ''))).strip()

def canonical(url):
    p=urlsplit(url)
    return urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip('/'), '', ''))

def normalize(raw, symbol, cutoff, lookback_days=4, aliases=(), provider='alpaca_benzinga', trusted_hosts=()):
    title=clean(raw.get('headline') or raw.get('title'))
    summary=clean(raw.get('summary') or raw.get('description'))
    url=raw.get('url') or raw.get('link') or ''
    p=urlsplit(url)
    if not title or p.scheme != 'https' or not p.hostname: return None,'invalid_article'
    if '/quote/' in p.path.lower(): return None,'quote_page'
    if trusted_hosts and p.hostname not in trusted_hosts: return None,'untrusted_host'
    pub=timestamp(raw.get('created_at') or raw.get('published_at'))
    if pub is None: return None,'missing_timestamp'
    if not cutoff-timedelta(days=lookback_days) <= pub <= cutoff: return None,'outside_window'
    updated=timestamp(raw.get('updated_at'))
    if updated and updated>cutoff: return None,'updated_after_cutoff'
    text=(title+' '+summary).lower()
    direct=any(re.search(r'\b'+re.escape(a.lower())+r'\b',text) for a in aliases)
    direct=direct or bool(re.search(r'\b'+re.escape(symbol)+r'\b',title))
    if not direct: return None,'tag_only_not_issuer_news'
    return {'symbol':symbol,'title':title,'url':canonical(url),
            'published_at_utc':pub.isoformat(),'publisher':provider,
            'source_description':summary,'relevance':'DIRECT_ISSUER',
            'ingested_at_utc':datetime.now(timezone.utc).isoformat(),
            'historical_observation':'reconstructed_now',
            'age_hours':round((cutoff-pub).total_seconds()/3600,2)},'accepted'

def parse_rss(body,symbol,cutoff,lookback_days=4):
    config=ISSUER_FEEDS[symbol]
    accepted=[]; rejected=[]
    for item in ET.fromstring(body).findall('./channel/item'):
        raw={'title':item.findtext('title'),'description':item.findtext('description'),
             'link':item.findtext('link'),'published_at':item.findtext('pubDate')}
        record,reason=normalize(raw,symbol,cutoff,lookback_days,config['aliases'],'issuer_rss',config['hosts'])
        if record: accepted.append(record)
        else: rejected.append({'title':clean(raw['title']),'reason':reason})
    return accepted,rejected

def fetch_fallback(symbol,cutoff,deadline,lookback_days=4):
    if symbol not in ISSUER_FEEDS: return {'symbol':symbol,'status':'NO_VERIFIED_FEED','articles':[]}
    remaining=deadline-time.monotonic()
    if remaining<=0: return {'symbol':symbol,'status':'BUDGET_EXHAUSTED','articles':[]}
    try:
        req=Request(ISSUER_FEEDS[symbol]['url'],headers={'User-Agent':'AI-Screener News/1.0'})
        with urlopen(req,timeout=min(6,remaining)) as response:
            body=response.read(2_000_001)
        if len(body)>2_000_000: raise ValueError('response_too_large')
        articles,rejected=parse_rss(body,symbol,cutoff,lookback_days)
        return {'symbol':symbol,'status':'OK' if articles else 'NO_QUALIFYING_NEWS',
                'articles':articles,'rejected':rejected,'source':ISSUER_FEEDS[symbol]['url']}
    except Exception as e:
        return {'symbol':symbol,'status':'SOURCE_ERROR','articles':[], 'error':type(e).__name__}

def screen_fields(articles,status):
    records=sorted({a['url']:a for a in articles}.values(),key=lambda a:a['published_at_utc'],reverse=True)[:3]
    out={'News Status':status,'News Records':records,'Daily Digest AI Status':'PENDING_AI' if records else 'NO_QUALIFYING_NEWS'}
    for i in range(3):
        suffix='' if i==0 else ' '+str(i+1)
        a=records[i] if i<len(records) else {}
        out['News Title'+suffix]=a.get('title')
        out['News URL'+suffix]=a.get('url')
        out['News Published At'+suffix]=a.get('published_at_utc')
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--symbols',required=True);p.add_argument('--cutoff',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();cutoff=timestamp(args.cutoff)
    if cutoff is None:p.error('cutoff requires explicit timezone')
    deadline=time.monotonic()+20
    results=[fetch_fallback(s.strip(),cutoff,deadline) for s in args.symbols.split(',')[:20]]
    with open(args.output,'w') as f:json.dump({'cutoff':cutoff.isoformat(),'results':results},f,indent=2)
    print({r['symbol']:r['status'] for r in results})
