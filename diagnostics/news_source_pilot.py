#!/usr/bin/env python3
"""Read-only bounded pilot. Never writes production data or accesses API keys."""
import argparse, csv, json, re, sys, time, subprocess, types
from pathlib import Path
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlparse
from xml.etree import ElementTree as ET
from email.utils import parsedate_to_datetime
from html import unescape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Existing parser has a requests import, but custom getter below uses stdlib.
try:
    import requests
except ImportError:
    requests = types.ModuleType('requests')
    requests.RequestException = type('RequestException', (Exception,), {})
    requests.get = None
    sys.modules['requests'] = requests
from collectors.news_sources import SharedNewsFeeds, direct_issuer_title

WORKER = '''import urllib.request,json,sys
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs): return None
try:
 r=urllib.request.build_opener(NoRedirect).open(urllib.request.Request(sys.argv[1],headers={"User-Agent":"AI-Screener bounded research/1.0"}),timeout=6)
 body=r.read(2000001)
 print(json.dumps({"status":r.status,"url":r.url,"body":body.decode("utf-8",errors="replace")}))
except Exception as e:
 print(json.dumps({"status":getattr(e,"code",None),"error":type(e).__name__+": "+str(e)[:160]}))
'''

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--input', required=True)
    ap.add_argument('--output', default=str(ROOT/'docs/evidence/news_combination_pilot_2026-10-12.json'))
    ap.add_argument('--seconds', type=int, default=420)
    args=ap.parse_args()
    started=time.monotonic(); cutoff=datetime.now(timezone.utc); lower=cutoff-timedelta(days=4)
    rows=list(csv.DictReader(open(args.input)))
    # Six continuity names; 24 quantile-spaced market-cap rows including both extremes.
    by={r['Ticker']:r for r in rows}; chosen=[by[t] for t in ['GRC','NGVT','JOE','VIR','STGW','UNFI']]
    others=sorted((r for r in rows if r not in chosen),key=lambda r:(float(r['Market Cap'] or 0),r['Ticker']))
    chosen += [others[round(i*(len(others)-1)/23)] for i in range(24)]
    output={'cutoff_utc':cutoff.isoformat(),'lower_bound_utc':lower.isoformat(),'input':args.input,
      'sampling':'Six previous continuity names plus 24 evenly spaced market-cap order statistics, sorted ascending with ticker tie break; no source-response selection.',
      'request_timeout_seconds':8,'max_requests':90,'max_retries':0,'stage_budget_seconds':args.seconds,
      'requests':[],'companies':[],'newscatcher':{'status':'NOT_TESTED_BY_HARNESS','reason':'Package installation/adaptation results must be recorded separately with the dated live experiment.'},
      'untested_keyed_sources':['FreeNewsAPI.io','Massive','Eulerpool','Exa','Marketaux','Finnhub','TheNewsAPI','NewsData.io'],
      'sample':[{'ticker':r['Ticker'],'company':r['Company'],'market_cap':r['Market Cap'],'website':r['Company Website']} for r in chosen]}
    last={}
    def save():
        output['elapsed_seconds']=round(time.monotonic()-started,3)
        p=Path(args.output);p.parent.mkdir(parents=True,exist_ok=True)
        tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(output,indent=2));tmp.replace(p)
    def get(url, **_):
        if time.monotonic()-started>=args.seconds or len(output['requests'])>=90:
            raise requests.RequestException('PILOT_BUDGET_EXHAUSTED')
        host=urlparse(url).hostname; delay=max(0,1.1-(time.monotonic()-last.get(host,0)))
        if delay: time.sleep(delay)
        if time.monotonic()-started>=args.seconds:
            raise requests.RequestException('PILOT_BUDGET_EXHAUSTED_AFTER_SPACING')
        t=time.monotonic()
        try:
            p=subprocess.run([sys.executable,'-c',WORKER,url],capture_output=True,text=True,timeout=min(8,max(.1,args.seconds-(t-started))))
            result=json.loads(p.stdout)
        except subprocess.TimeoutExpired: result={'error':'WALL_TIMEOUT','status':None}
        except Exception as e: result={'error':type(e).__name__,'status':None}
        last[host]=time.monotonic()
        output['requests'].append({'url':url,'status':result.get('status'),'error':result.get('error'),'elapsed_seconds':round(time.monotonic()-t,3)})
        if result.get('status')!=200: raise requests.RequestException(result.get('error') or str(result.get('status')))
        class Response:
            content=result['body'].encode();url=result['url']
            def raise_for_status(self): pass
        return Response()
    feeds=SharedNewsFeeds(getter=get,issuer_request_budget=30)
    shared=feeds.load()
    output['wire_feed_successes']=list(shared.successes);output['wire_feed_failures']=list(shared.failures)
    output['wire_feed_observed_items']=len(shared.items)
    save()
    quote=re.compile(r'\bstock (?:price|quote|forecast|prediction|analysis)|\bquote\b|holding history|top competitors|stock market watch|insider trading activity today',re.I)
    def valid(item):
        c=item['content'];d=datetime.fromisoformat(c['pubDate'])
        return lower<=d<=cutoff and not quote.search(c['title'])
    for i,r in enumerate(chosen):
        if time.monotonic()-started>=args.seconds: break
        ticker=r['Ticker'];company=r['Company']
        rec={'ticker':ticker,'company':company,'google_status':'NOT_SEARCHED','google_items':[]}
        query='"'+company+'" stock when:4d'
        url='https://news.google.com/rss/search?'+urlencode({'q':query,'hl':'en-US','gl':'US','ceid':'US:en'})
        try:
            payload=get(url).content
            if len(payload)>2_000_000 or b'<!DOCTYPE' in payload.upper() or b'<!ENTITY' in payload.upper():
                raise ValueError('Unsafe or oversized Google feed')
            tree=ET.fromstring(payload)
            rec['google_status']='SEARCHED';nodes=tree.findall('.//item')
            rec['google_raw_count']=len(nodes)
            for n in nodes[:30]:
                title=unescape(n.findtext('title') or '');link=n.findtext('link') or ''
                date=n.findtext('pubDate') or '';source=n.findtext('source') or ''
                try:
                    pub=parsedate_to_datetime(date)
                    if pub.tzinfo is None or pub.utcoffset() is None: pub=None
                    else: pub=pub.astimezone(timezone.utc)
                except Exception: pub=None
                why=[]
                if not pub or not lower<=pub<=cutoff: why.append('RSS_DATE_OUTSIDE_WINDOW_OR_INVALID')
                if quote.search(title): why.append('QUOTE_OR_GENERIC_PAGE')
                if not direct_issuer_title(title,ticker,company): why.append('ISSUER_TITLE_NOT_VERIFIED')
                rec['google_items'].append({'title':title,'google_url':link,'publisher':source,'rss_date':date,'rejections':why,'original_url_status':'UNRESOLVED','original_publication_status':'UNVERIFIED'})
            rec['google_relevant_dated_discovery_count']=sum(not x['rejections'] for x in rec['google_items'])
        except Exception as e: rec['google_status']='SOURCE_FAILED';rec['google_error']=str(e)[:180]
        wire=feeds.items_for(ticker,company)
        issuer=feeds.issuer_items_for(ticker,company,r['Company Website'])
        rec['wire_eligible_items']=[x['content'] for x in wire.items if valid(x)]
        rec['issuer_eligible_items']=[x['content'] for x in issuer.items if valid(x)]
        rec['issuer_successes']=list(issuer.successes);rec['issuer_failures']=list(issuer.failures)
        rec['issuer_status']='SEARCHED_FEED' if issuer.successes else ('SOURCE_FAILED_OR_NO_FEED' if issuer.failures else 'NO_VERIFIED_SITE_OR_BUDGET_DEFERRED')
        output['companies'].append(rec);save()
        if (i+1)%5==0: print(f'Progress {i+1}/30 companies; {len(output["requests"])} requests; {output["elapsed_seconds"]} seconds',flush=True)
    output['summary']={
      'companies_completed':len(output['companies']),
      'google_searched':sum(r['google_status']=='SEARCHED' for r in output['companies']),
      'google_with_relevant_dated_discovery':sum(r.get('google_relevant_dated_discovery_count',0)>0 for r in output['companies']),
      'wire_with_eligible_publisher_records':sum(bool(r['wire_eligible_items']) for r in output['companies']),
      'issuer_with_eligible_publisher_records':sum(bool(r['issuer_eligible_items']) for r in output['companies']),
      'combined_with_eligible_publisher_records':sum(bool(r['wire_eligible_items'] or r['issuer_eligible_items']) for r in output['companies']),
      'google_with_verified_original_date_and_url':0,
      'warning':'Google counts are discovery only; RSS dates and redirect links are not verified publisher dates/URLs. Eligible wire/issuer records carry publisher feed dates and original URLs but article-page independent date checks are pending.'}
    save();print(json.dumps(output['summary']),flush=True)

if __name__=='__main__': main()
