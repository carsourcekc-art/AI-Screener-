#!/usr/bin/env python3
"""Checkpointed public-feed/extraction experiment; no production writes or keys."""
import argparse, csv, json, re, subprocess, sys, time
from pathlib import Path
from datetime import datetime,timedelta,timezone
from urllib.parse import urlparse,urljoin
from email.utils import parsedate_to_datetime
ROOT=Path(__file__).resolve().parents[1]
WORKER=r'''import urllib.request,json,sys
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k): return None
try:
 r=urllib.request.build_opener(NoRedirect).open(urllib.request.Request(sys.argv[1],headers={'User-Agent':'AI-Screener public source research/1.0','Accept':'application/rss+xml,application/atom+xml,text/html,application/json'}),timeout=6)
 b=r.read(2000001)
 print(json.dumps({'status':r.status,'url':r.url,'headers':dict(r.headers),'bytes':len(b),'body':b.decode('utf-8','replace')}))
except Exception as e: print(json.dumps({'status':getattr(e,'code',None),'error':type(e).__name__+': '+str(e)[:200],'headers':dict(getattr(e,'headers',{}) or {})}))
'''
def dt(v):
 try: d=datetime.fromisoformat(str(v).replace('Z','+00:00'))
 except Exception:
  try:d=parsedate_to_datetime(str(v))
  except Exception:return None
 return d.astimezone(timezone.utc) if d.tzinfo else None

def main():
 p=argparse.ArgumentParser();p.add_argument('--deps',required=True);p.add_argument('--cutoff',required=True);p.add_argument('--seconds',type=int,default=480);p.add_argument('--input',required=True);a=p.parse_args()
 sys.path.insert(0,a.deps)
 from bs4 import BeautifulSoup
 import feedparser
 started=time.monotonic();last={};cutoff=dt(a.cutoff);lower=cutoff-timedelta(days=4)
 prior=json.loads((ROOT/'docs/evidence/news_combination_pilot_2026-10-12.json').read_text())
 rows={r['Ticker']:r for r in csv.DictReader(Path(a.input).open())}
 sample=[{'ticker':r['ticker'],'company':rows[r['ticker']]['Company'],'market_cap':rows[r['ticker']]['Market Cap'],'website':rows[r['ticker']]['Company Website']} for r in prior['sample']]
 out={'input_csv':a.input,'cutoff_utc':cutoff.isoformat(),'lower_bound_utc':lower.isoformat(),'sample':sample,'limits':{'request_wall_seconds':8,'spacing_per_host_seconds':1.1,'maximum_http_attempts':55,'total_stage_seconds':a.seconds,'redirects_automatic':False,'retries':0},'requests':[],'feeds':[],'publisher_discovery':[],'articles':[],'packages':{'BeautifulSoup':'LIVE_TESTED','feedparser':'LIVE_TESTED','newscatcher':'CATALOG_READ_ONLY_PACKAGE_IMPORT_NOT_USED','newspaper4k':'PENDING_IMPORT','newspaper3k':'NOT_TESTED_OLDER_EQUIVALENT','Crawl4AI':'NOT_TESTED_HEAVY_BROWSER_NOT_NEEDED_FOR_ACCESSIBLE_HTML'},'body_hashes_not_full_articles':True}
 dest=ROOT/'docs/evidence/keyless_feed_extraction_test_2026-10-12.json';dest.parent.mkdir(parents=True,exist_ok=True)
 def save():
  out['elapsed_seconds']=round(time.monotonic()-started,3);temp=dest.with_suffix('.tmp');temp.write_text(json.dumps(out,indent=2));temp.replace(dest)
 def get(url):
  host=urlparse(url).hostname
  delay=max(0,1.1-(time.monotonic()-last.get(host,0)));time.sleep(delay)
  if time.monotonic()-started>=a.seconds or len(out['requests'])>=55:raise RuntimeError('STAGE_BUDGET_EXHAUSTED')
  t=time.monotonic()
  try:r=json.loads(subprocess.run([sys.executable,'-c',WORKER,url],capture_output=True,text=True,timeout=min(8,a.seconds-(t-started))).stdout)
  except subprocess.TimeoutExpired:r={'status':None,'error':'WALL_TIMEOUT'}
  except Exception as e:r={'status':None,'error':type(e).__name__}
  last[host]=time.monotonic();meta={k:v for k,v in {'requested_url':url,**r,'elapsed_seconds':round(time.monotonic()-t,3)}.items() if k!='body'}
  meta['headers']={k:v for k,v in meta.get('headers',{}).items() if k.lower() in {'content-type','date','last-modified','etag','location','cache-control','content-encoding'}}
  out['requests'].append(meta);save()
  if r.get('status') in (301,302,303,307,308):
   loc=r.get('headers',{}).get('Location') or r.get('headers',{}).get('location')
   r['redirect_url']=urljoin(url,loc) if loc else None
  return r
 def match(title):
  norm=re.sub('[^a-z0-9 ]',' ',title.lower());norm=re.sub(r'\s+',' ',norm)
  hits=[]
  for row in sample:
   alias=re.sub(r'\b(?:incorporated|inc|corporation|corp|limited|ltd|plc|the|company|co)\b','',row['company'].lower());alias=re.sub('[^a-z0-9 ]',' ',alias);alias=re.sub(r'\s+',' ',alias).strip()
   if len(alias)>=5 and re.search(r'\b'+re.escape(alias)+r'\b',norm):hits.append(row['ticker'])
  return hits
 def feed(label,url,origin):
  r=get(url);rec={'source':label,'url':url,'endpoint_provenance':origin,'http_status':r.get('status'),'error':r.get('error'),'date_semantics':'Publisher RSS publication; not independently article verified'}
  if r.get('status')==200:
   b=r.get('body','')
   if len(b)>2000000 or '<!ENTITY' in b.upper():rec['parse_error']='OVERSIZED_OR_ENTITY'
   else:
    f=feedparser.parse(b);rec['bozo']=bool(f.bozo);rec['entry_count']=len(f.entries);rec['sample_matches']=[];dates=[]
    for e in f.entries:
     pub=dt(e.get('published',''));hits=match(e.get('title',''));dates.append(pub.isoformat() if pub else None)
     if hits:rec['sample_matches'].append({'tickers':hits,'title':e.get('title'),'publisher_url':e.get('link'),'published':e.get('published'),'within_window':bool(pub and lower<=pub<=cutoff),'original_article_date_verified':False})
    valid=sorted(x for x in dates if x);rec['oldest_publication']=valid[0] if valid else None;rec['newest_publication']=valid[-1] if valid else None
  out['feeds'].append(rec);save();print('FEED',label,rec.get('entry_count'),rec.get('http_status'),flush=True)
 # Official publisher page discovery, maximum two actual HTML-linked endpoints each.
 sites=[('CNBC RSS directory','https://www.cnbc.com/rss-feeds/'),('MarketWatch','https://www.marketwatch.com/'),('Vir Biotechnology issuer','https://www.vir.bio'),('Stagwell issuer','https://www.stagwellglobal.com'),('Keros issuer','https://www.kerostx.com'),('Anixa issuer','https://www.anixa.com')]
 for name,url in sites:
  r=get(url);links=[]
  if r.get('status')==200:
   soup=BeautifulSoup(r['body'],'html.parser')
   for el in soup.select('link[href],a[href]'):
    href=urljoin(url,el.get('href',''));typ=el.get('type','')
    if not re.search(r'\.(?:css|js)(?:\?|$)',href,re.I) and ('rss' in typ or 'atom' in typ or re.search(r'(?:/rss|rss\?|\.rss(?:\?|$)|feed\.xml|view\.xml)',href,re.I)) and urlparse(href).scheme in ('http','https') and href not in links:links.append(href)
  out['publisher_discovery'].append({'publisher':name,'official_page':url,'status':r.get('status'),'error':r.get('error'),'feed_links_discovered':links[:12]});save()
  for found in links[:2]:feed(name,found,{'type':'OFFICIAL_HTML_LINK','page':url})
 for name,url in [('PRNewswire','https://www.prnewswire.com/rss/news-releases-list.rss'),('GlobeNewswire','https://www.globenewswire.com/RssFeed/orgclass/1/feedTitle/GlobeNewswire%20-%20News%20Releases'),('Recovered Google broad topic','https://news.google.com/rss/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx1YlY4U0FtVnVHZ0pWVXlnQVAB?hl=en-US&gl=US&ceid=US:en')]:feed(name,url,{'type':'VERIFIED_EXISTING_ENDPOINT_OR_USER_RECOVERED_LINK'})
 # One documented static feed and raw GitHub endpoint repair only after failure.
 url='https://saurav.tech/NewsAPI/top-headlines/category/business/us.json';r=get(url);static={'url':url,'status':r.get('status'),'error':r.get('error')}
 if r.get('status')!=200:
  repaired='https://raw.githubusercontent.com/SauravKanchan/NewsAPI/master/top-headlines/category/business/us.json';r=get(repaired);static['single_documented_repo_repair']={'url':repaired,'status':r.get('status'),'error':r.get('error')}
 if r.get('status')==200:
  try:
   j=json.loads(r['body']);entries=j.get('articles',[]);static['article_count']=len(entries);static['matched_articles']=[{'title':e.get('title'),'url':e.get('url'),'date':e.get('publishedAt'),'tickers':match(e.get('title') or '')} for e in entries if match(e.get('title') or '')];static['newest_publication']=max((e.get('publishedAt') or '' for e in entries),default='')
  except Exception as e:static['parse_error']=type(e).__name__
 out['static_general']=static;save()
 try:
  import newspaper
  out['packages']['newspaper4k']='IMPORT_OK'
 except Exception as e:out['packages']['newspaper4k']='IMPORT_FAILED_'+type(e).__name__+': '+str(e)[:120];newspaper=None
 article_urls=[('VIR','https://ca.investing.com/news/stock-market-news/vir-biotechnology-stock-hits-52week-high-at-1196-usd-93CH-4873947'),('NGVT','https://simplywall.st/stocks/us/materials/nyse-ngvt/ingevity/news/ingevity-ngvt-just-gave-investors-something-to-think-about'),('KROS','https://www.marketbeat.com/instant-alerts/analyst-keros-therapeutics-nasdaq-kros-raised-to-sell-at-wall-street-zen-2026-10-10/'),('JOE','https://www.businesswire.com/news/home/20261012478634/en/The-St.-Joe-Company-Provides-Preliminary-Update-on-Northwest-Florida-Properties-Post-Hurricane-Isaias'),('VIR_STALE_CONTROL','https://stocktwits.com/news-articles/markets/equity/why-did-vir-biotechnology-stock-surge-after-hours-today/cZRvizgR4zI')]
 for ticker,url in article_urls:
  r=get(url);rec={'ticker':ticker,'requested_url':url,'status':r.get('status'),'error':r.get('error'),'extractor':'BeautifulSoup4','original_publication_candidates':[],'date_modified_candidates':[]}
  if r.get('status')==200:
   soup=BeautifulSoup(r['body'],'html.parser');rec['page_title']=soup.title.get_text(' ',strip=True) if soup.title else None;can=soup.select_one('link[rel="canonical"]');rec['canonical_url']=urljoin(url,can.get('href')) if can and can.get('href') else None
   def walk(v):
    if isinstance(v,dict):
     for k,val in v.items():
      if k=='datePublished':rec['original_publication_candidates'].append({'value':val,'evidence':'JSON_LD_datePublished'})
      if k=='dateModified':rec['date_modified_candidates'].append(val)
      walk(val)
    elif isinstance(v,list):
     for x in v:walk(x)
   for el in soup.select('script[type="application/ld+json"]'):
    try:walk(json.loads(el.string or el.get_text()))
    except Exception:pass
   for el in soup.select('meta[property],meta[name]'):
    key=el.get('property') or el.get('name')
    if key in ('article:published_time','datePublished','pubdate','date'):rec['original_publication_candidates'].append({'value':el.get('content'),'evidence':'META_'+key})
   parsed=[dt(x['value']) for x in rec['original_publication_candidates']];parsed=[x for x in parsed if x];rec['dated_within_window']=bool(parsed and all(lower<=x<=cutoff for x in parsed));rec['publication_conflict']=len(set(x.isoformat() for x in parsed))>1
   body=soup.select_one('article');paras=(body or soup).select('p');text=' '.join(x.get_text(' ',strip=True) for x in paras);rec['paragraph_characters']=len(text);rec['article_tag_present']=body is not None;rec['text_scope']='ARTICLE_TAG' if body else 'ALL_PARAGRAPHS_POTENTIALLY_NAVIGATION';rec['matched_company_names']=match((rec['page_title'] or '')+' '+text[:20000]);rec['classification']='ACCEPTED_DATE_AND_IDENTITY' if rec['dated_within_window'] and ticker in rec['matched_company_names'] and not rec['publication_conflict'] else 'REJECTED_OR_UNVERIFIED'
   if newspaper:
    try:
     art=newspaper.Article(url);art.set_html(r['body']);art.parse();rec['newspaper4k']={'title':art.title,'text_characters':len(art.text),'publish_date':str(art.publish_date)}
    except Exception as e:rec['newspaper4k']={'error':type(e).__name__+': '+str(e)[:120]}
  out['articles'].append(rec);save();print('ARTICLE',ticker,rec.get('classification'),flush=True)
 out['summary']={'feed_attempts':len(out['feeds']),'feed_successes':sum(x.get('entry_count',0)>0 for x in out['feeds']),'article_http_successes':sum(x.get('status')==200 for x in out['articles']),'dated_identity_articles_accepted':sum(x.get('classification')=='ACCEPTED_DATE_AND_IDENTITY' for x in out['articles']),'http_attempts':len(out['requests'])};save();print(json.dumps(out['summary']),flush=True)
if __name__=='__main__':main()
