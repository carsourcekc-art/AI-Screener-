"""Bounded research-only Open News test; invoke with installed open-news-api 1.0.4.
No keys, production edits, browser rendering, proxy rotation or refresh streams.
"""
import datetime as dt, json, multiprocessing as mp, os, pathlib, queue, threading, time, urllib.parse
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/evidence/keyless_open_news_test_2026-10-12.json'
CUTOFF=dt.datetime.fromisoformat('2026-10-12T23:54:12.944591+00:00'); START=CUTOFF-dt.timedelta(days=4)
COMPANIES={'GRC':'Gorman-Rupp','NGVT':'Ingevity','JOE':'St. Joe Company','VIR':'Vir Biotechnology','STGW':'Stagwell','UNFI':'United Natural Foods','ANIX':'Anixa Biosciences','BCYC':'Bicycle Therapeutics','BNED':'Barnes & Noble Education','CYPH':'Cypherpunk Technologies'}
CONTROLS={
'VIR':'https://ca.investing.com/news/stock-market-news/vir-biotechnology-stock-hits-52week-high-at-1196-usd-93CH-4873947',
'NGVT':'https://simplywall.st/stocks/us/materials/nyse-ngvt/ingevity/news/ingevity-ngvt-just-gave-investors-something-to-think-about',
'KROS':'https://www.marketbeat.com/instant-alerts/analyst-keros-therapeutics-nasdaq-kros-raised-to-sell-at-wall-street-zen-2026-10-10/',
'JOE':'https://www.businesswire.com/news/home/20261012478634/en/The-St.-Joe-Company-Provides-Preliminary-Update-on-Northwest-Florida-Properties-Post-Hurricane-Isaias',
'VIR_STALE':'https://stocktwits.com/news-articles/markets/equity/why-did-vir-biotechnology-stock-surge-after-hours-today/cZRvizgR4zI'}

def child(q,op,args):
    import logging, httpx, requests, urllib.request
    logging.basicConfig(level=logging.ERROR)
    lock=threading.Lock(); last={}; calls=[]; html=[]
    def pace(url):
        host=urllib.parse.urlparse(str(url)).netloc
        with lock:
            delay=max(0,1-(time.monotonic()-last.get(host,0)))
            time.sleep(delay); last[host]=time.monotonic()
            calls.append({'host':host,'at':last[host]}); return len(calls)-1
    hs=httpx.Client.send
    def hsend(self,request,*a,**kw):
        i=pace(request.url)
        result=hs(self,request,*a,**kw)
        calls[i]['status']=result.status_code
        if 'text/html' in result.headers.get('content-type',''): html.append(result.text)
        return result
    httpx.Client.send=hsend
    rs=requests.Session.send
    def rsend(self,request,*a,**kw):
        i=pace(request.url); kw['timeout']=min(float(kw.get('timeout') or 6),6)
        result=rs(self,request,*a,**kw); calls[i]['status']=result.status_code; return result
    requests.Session.send=rsend
    us=urllib.request.OpenerDirector.open
    def uopen(self,fullurl,data=None,timeout=6):
        pace(getattr(fullurl,'full_url',fullurl))
        return us(self,fullurl,data,min(float(timeout),6))
    urllib.request.OpenerDirector.open=uopen
    try:
        import open_news
        if op=='decoder_repair':
            from googlenewsdecoder import gnewsdecoder
            result=gnewsdecoder(args['url'],timeout=5)
        elif op in ['google','google_compat']:
            if op=='google_compat':
                import importlib
                resolver=importlib.import_module('open_news.fetch.url_resolver')
                from googlenewsdecoder import gnewsdecoder
                resolver.new_decoderv1=lambda url: gnewsdecoder(url,timeout=4)
            result=open_news.search(args['company'],query_mode='exact_phrase',start_date=START.date(),end_date=CUTOFF.date(),max_results=1 if op=='google_compat' else 3,country='US',full_content=False,sort_by='date',dedupe=True)
        elif op=='ddg':
            # Isolate its actual DDGS tier, with same custom issuer query.
            # Public fetch is category-only; no claim this is public company search.
            import open_news.feeds.duckduckgo_engine as engine
            from open_news.config import FetchConfig
            engine._ddg_query=lambda config: args['company']
            result=engine._try_ddgs(FetchConfig(category='business',location='us',time_limit='w',max_results=3))
        elif op=='article':
            a=open_news.get_article(args['url'],timeout=6,js=False)
            from bs4 import BeautifulSoup
            originals=[]; modified=[]
            def walk(x):
                if isinstance(x,dict):
                    if x.get('datePublished'): originals.append({'kind':'jsonld_datePublished','value':x['datePublished']})
                    if x.get('dateModified'): modified.append(x['dateModified'])
                    for v in x.values(): walk(v)
                elif isinstance(x,list):
                    for v in x: walk(v)
            for page in html:
                soup=BeautifulSoup(page,'html.parser')
                for tag in soup.find_all('script',type='application/ld+json'):
                    try: walk(json.loads(tag.string or tag.get_text()))
                    except Exception: pass
                for tag in soup.find_all('meta'):
                    key=(tag.get('property') or tag.get('name') or '').lower()
                    if key in ['article:published_time','datepublished','pubdate','publish_date','date'] and tag.get('content'):
                        originals.append({'kind':'meta_'+key,'value':tag['content']})
            a['text_chars']=len(a.pop('text','')); a.pop('authors',None); a.pop('images',None); a.pop('videos',None)
            a['original_date_evidence']=originals; a['modification_dates']=modified
            valid=[]
            for entry in originals:
                try:
                    d=dt.datetime.fromisoformat(str(entry['value']).replace('Z','+00:00'))
                    if d.tzinfo and START<=d<=CUTOFF: valid.append(entry)
                except Exception: pass
            a['strict_window_verified']=bool(valid)
            result=a
        else: raise ValueError(op)
        q.put({'status':'completed','result':result,'observable_requests':calls,'opaque_native_network':op=='ddg'})
    except Exception as e:
        q.put({'status':'error','error':type(e).__name__+': '+str(e)[:350],'observable_requests':calls})

def main():
    import sys
    compat='--compat' in sys.argv
    begun=time.monotonic(); report={'package':'open-news-api','version':'1.0.4','python':'3.12','cutoff':CUTOFF.isoformat(),'start':START.isoformat(),'limits':{'operation_seconds':8,'stage_seconds':480,'logical_operations':45,'observable_host_spacing_seconds':1,'native_ddgs_http_counts':'opaque; eight-second process deadline only'},'records':[]}
    def save():
        report['elapsed_seconds']=round(time.monotonic()-begun,3)
        tmp=OUT.with_suffix('.tmp');tmp.write_text(json.dumps(report,indent=2,default=str));tmp.replace(OUT)
    def run(op,ticker,args):
        if time.monotonic()-begun>=480 or len(report['records'])>=45:return None
        time.sleep(1)
        q=mp.Queue();p=mp.Process(target=child,args=(q,op,args)); t=time.monotonic();p.start();p.join(8)
        if p.is_alive():p.terminate();p.join(1);r={'status':'wall_timeout','result':None}
        else:
            try:r=q.get(timeout=.2)
            except queue.Empty:r={'status':'worker_exit','exitcode':p.exitcode}
        r.update({'operation':op,'ticker':ticker,'input':args,'elapsed_seconds':round(time.monotonic()-t,3)})
        report['records'].append(r);save();print(op,ticker,r['status'],len(r.get('result') or []) if isinstance(r.get('result'),list) else '',flush=True);return r
    if compat:
        report=json.loads(OUT.read_text())
        report['primary_stage_seconds']=report['elapsed_seconds']
        report['compatibility_fix']='Mapped removed new_decoderv1 import to current gnewsdecoder; one bounded adaptation, max_results1.'
        for ticker,company in list(COMPANIES.items())[:6]: run('google_compat',ticker,{'company':company})
        report['compatibility_stage_seconds']=round(time.monotonic()-begun,3); save(); return
    discoveries=[]
    for ticker,company in COMPANIES.items():
        r=run('google',ticker,{'company':company})
        if r and r.get('status')=='completed':
            for a in r.get('result',[]):
                if a.get('url') and urllib.parse.urlparse(a['url']).netloc!='news.google.com': discoveries.append((ticker,a['url']))
    for ticker,company in list(COMPANIES.items())[:6]:run('ddg',ticker,{'company':company})
    for ticker,url in CONTROLS.items():run('article',ticker,{'url':url,'kind':'publisher_control'})
    for ticker,url in discoveries[:10]:run('article',ticker,{'url':url,'kind':'live_discovery'})
    report['completed']=True;save()
if __name__=='__main__':mp.set_start_method('spawn');main()
