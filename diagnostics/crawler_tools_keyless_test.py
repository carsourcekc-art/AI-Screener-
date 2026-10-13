#!/usr/bin/env python3
"""Bounded, keyless article-extraction pilot. Each worker has a process-group deadline."""
import argparse,datetime,json,os,pathlib,signal,subprocess,sys,time
from html.parser import HTMLParser
ROOT=pathlib.Path(__file__).resolve().parents[1]
EVIDENCE=ROOT/'docs/evidence/keyless_crawler_tools_test_2026-10-12.json'
URLS=[('JOE','fresh','https://www.businesswire.com/news/home/20261012478634/en/The-St.-Joe-Company-Provides-Preliminary-Update-on-Northwest-Florida-Properties-Post-Hurricane-Isaias'),('VIR','stale','https://stocktwits.com/news-articles/markets/equity/why-did-vir-biotechnology-stock-surge-after-hours-today/cZRvizgR4zI'),('NGVT','fresh','https://simplywall.st/stocks/us/materials/nyse-ngvt/ingevity/news/ingevity-ngvt-just-gave-investors-something-to-think-about')]
START=datetime.datetime.fromisoformat('2026-10-08T23:54:12.944591+00:00');END=START+datetime.timedelta(days=4)
class Metadata(HTMLParser):
 def __init__(self):super().__init__();self.active=False;self.buff='';self.records=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='script' and a.get('type')=='application/ld+json':self.active=True;self.buff=''
  if tag=='meta' and a.get('property',a.get('name','')).lower() in ['article:published_time','datepublished','pubdate']:
   self.records.append({'provenance':'meta:'+a.get('property',a.get('name','')),'value':a.get('content')})
 def handle_data(self,data):
  if self.active:self.buff+=data
 def handle_endtag(self,tag):
  if tag=='script' and self.active:
   self.active=False
   try:self.walk(json.loads(self.buff))
   except (ValueError,TypeError):pass
 def walk(self,obj):
  if isinstance(obj,dict):
   if 'datePublished'in obj:self.records.append({'provenance':'jsonld:datePublished','value':obj['datePublished']})
   for v in obj.values():self.walk(v)
  elif isinstance(obj,list):
   for v in obj:self.walk(v)
def dates(html):
 p=Metadata();p.feed(html or '');out=[]
 for x in p.records:
  try:
   d=datetime.datetime.fromisoformat(str(x['value']).replace('Z','+00:00'))
   x['timezone_known']=d.tzinfo is not None
   x['in_window']=(START<=d<=END) if d.tzinfo else None
  except ValueError:x['in_window']=None
  out.append(x)
 return out
async def crawl(url,http_only=False):
 from crawl4ai import AsyncWebCrawler,BrowserConfig,CrawlerRunConfig,CacheMode
 config=BrowserConfig(headless=True,verbose=False)
 strategy=None
 if http_only:
  from crawl4ai.async_crawler_strategy import AsyncHTTPCrawlerStrategy
  from crawl4ai import HTTPCrawlerConfig
  strategy=AsyncHTTPCrawlerStrategy(browser_config=HTTPCrawlerConfig(),max_connections=1)
 async with AsyncWebCrawler(config=config,crawler_strategy=strategy) as crawler:
  r=await crawler.arun(url=url,config=CrawlerRunConfig(cache_mode=CacheMode.BYPASS,page_timeout=10000,wait_until='domcontentloaded',proxy_config=({'server':os.environ.get('HTTPS_PROXY')} if http_only and os.environ.get('HTTPS_PROXY') else None)))
  md=r.markdown.raw_markdown if hasattr(r.markdown,'raw_markdown') else str(r.markdown or '')
  return {'status':'EXTRACTED' if r.success else 'SOURCE_FAILED','http_status':r.status_code,'title':r.metadata.get('title') if r.metadata else None,'text_chars':len(md),'text_excerpt':md[:600],'publication_metadata':dates(r.html),'error':r.error_message,'resolved_url':getattr(r,'redirected_url',None)}
def worker(backend,url):
 if backend=='newspaper3k':
  from newspaper import Article
  a=Article(url,request_timeout=10);a.download();a.parse()
  return {'status':'EXTRACTED' if a.text else 'NO_TEXT','title':a.title,'text_chars':len(a.text),'text_excerpt':a.text[:600],'library_publish_date':a.publish_date.isoformat() if a.publish_date else None,'publication_metadata':dates(a.html),'meta_lang':a.meta_lang,'canonical_link':a.canonical_link}
 import asyncio
 return asyncio.run(crawl(url,http_only=backend=='crawl4ai_http'))
def run(command,timeout,env):
 a=time.monotonic();p=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env,start_new_session=True)
 try:out,err=p.communicate(timeout=timeout);return {'exit_code':p.returncode,'elapsed_seconds':round(time.monotonic()-a,3),'stdout':out,'stderr_tail':err[-1800:]}
 except subprocess.TimeoutExpired:
  os.killpg(p.pid,signal.SIGKILL);out,err=p.communicate();return {'exit_code':None,'elapsed_seconds':round(time.monotonic()-a,3),'status':'WALL_TIMEOUT','stderr_tail':err[-1800:]}
def save(report):
 EVIDENCE.parent.mkdir(exist_ok=True,parents=True);tmp=EVIDENCE.with_suffix('.tmp');tmp.write_text(json.dumps(report,indent=2));tmp.replace(EVIDENCE)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--worker',choices=['newspaper3k','crawl4ai','crawl4ai_http']);ap.add_argument('--url');ap.add_argument('--deps',default='/workspace/scratch/995d37e572d9/crawler_tool_deps');args=ap.parse_args()
 if args.worker:
  try:print(json.dumps(worker(args.worker,args.url)))
  except Exception as e:print(json.dumps({'status':'WORKER_ERROR','error_type':type(e).__name__,'error':str(e)[-1800:]}))
  return
 env=dict(os.environ,PYTHONPATH=args.deps+os.pathsep+str(ROOT));report={'started_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'window_start':START.isoformat(),'window_end':END.isoformat(),'scope':'selected article extraction, not news discovery or ticker coverage','tests':[],'setup':[]};save(report)
 overall=time.monotonic();browser_repair=False
 for backend in ['newspaper3k','crawl4ai','crawl4ai_http']:
  for ticker,expected,url in (URLS[:2] if backend=='crawl4ai_http' else URLS):
   if time.monotonic()-overall>240:report['stage_stopped']='240 second stage budget';save(report);return
   raw=run([sys.executable,__file__,'--worker',backend,'--url',url],15,env)
   try:result=json.loads(raw.pop('stdout','').strip().splitlines()[-1])
   except (ValueError,IndexError):result={'status':'PROCESS_FAILED'}
   item={'backend':backend,'ticker':ticker,'expected_window':expected,'url':url,**raw,**result};report['tests'].append(item);save(report);print(json.dumps({'backend':backend,'ticker':ticker,'status':item['status'],'elapsed':item['elapsed_seconds'],'chars':item.get('text_chars')}),flush=True)
   if backend=='crawl4ai' and not browser_repair and 'Executable doesn' in item.get('error',''):
    browser_repair=True
    repair=run([sys.executable,'-m','playwright','install','chromium','--only-shell'],60,env);repair.pop('stdout',None);report['setup'].append({'operation':'one bounded chromium installation',**repair});save(report)
    if repair.get('exit_code')==0:
     raw=run([sys.executable,__file__,'--worker',backend,'--url',url],15,env)
     try:result=json.loads(raw.pop('stdout','').strip().splitlines()[-1])
     except (ValueError,IndexError):result={'status':'PROCESS_FAILED'}
     report['tests'].append({'backend':backend,'ticker':ticker,'expected_window':expected,'url':url,'after_browser_repair':True,**raw,**result});save(report)
    else:
     break
 report['elapsed_seconds']=round(time.monotonic()-overall,3);report['finished_at_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();save(report)
if __name__=='__main__':main()
