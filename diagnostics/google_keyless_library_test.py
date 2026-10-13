"""Bounded read-only shipped Google RSS wrapper pilot. No production imports.

Install dependencies into a separate directory, then use --deps and --cutoff.
Each source callable runs in its own ten-second process; 50 HTTP attempt limit.
This intentionally exposes duplicate requests and unresolved Google URLs.
"""
import argparse, csv, datetime as dt, email.utils, json, multiprocessing as mp
import os, pathlib, re, socket, sys, time, urllib.parse, urllib.request

class FileCounter:
    def __init__(self,path):self.path=path
    @property
    def value(self):return json.loads(pathlib.Path(self.path).read_text())['counter']
    @value.setter
    def value(self,value):
        state=json.loads(pathlib.Path(self.path).read_text());state['counter']=value
        pathlib.Path(self.path).write_text(json.dumps(state))
class FileStamps(FileCounter):
    def get(self,key,default):return json.loads(pathlib.Path(self.path).read_text())['stamps'].get(key,default)
    def __setitem__(self,key,value):
        state=json.loads(pathlib.Path(self.path).read_text());state['stamps'][key]=value
        pathlib.Path(self.path).write_text(json.dumps(state))
class FileTrace(FileCounter):
    def append(self,value):
        state=json.loads(pathlib.Path(self.path).read_text());state['trace'].append(value)
        pathlib.Path(self.path).write_text(json.dumps(state))
    def __iter__(self):return iter(json.loads(pathlib.Path(self.path).read_text())['trace'])
class FileQueue:
    def __init__(self,path):self.path=path
    def put(self,value):pathlib.Path(self.path).write_text(json.dumps(value))
    def get(self,timeout=0):return json.loads(pathlib.Path(self.path).read_text())

def normalize(value):
    value = re.sub(r'\b(?:incorporated|inc|corporation|corp|company|co|plc|ltd|limited)\.?\b', '', value, flags=re.I)
    return re.sub(r'\s+', ' ', value).strip(' ,.')

def child(kind, value, deps, counter, stamps, trace, queue):
    os.setsid()
    sys.path[:0] = deps
    socket.setdefaulttimeout(5)
    import requests
    original_send = requests.sessions.Session.send
    original_open = urllib.request.OpenerDirector.open
    def gate(url, method):
        host = urllib.parse.urlsplit(url).hostname or ''
        if counter.value >= 50: raise RuntimeError('HTTP_ATTEMPT_BUDGET')
        delay = max(0, stamps.get(host, 0) + 1 - time.monotonic())
        if delay: time.sleep(delay)
        counter.value += 1
        actual_start=time.monotonic()
        stamps[host] = actual_start
        trace.append({'url':url,'method':method,'started_monotonic':actual_start})
    def send(session, request, **kw):
        gate(request.url, request.method)
        kw['timeout'] = min(float(kw.get('timeout') or 5),5)
        return original_send(session, request, **kw)
    def open_(opener, req, data=None, timeout=5):
        gate(req.full_url if hasattr(req,'full_url') else req, 'POST' if data else 'GET')
        return original_open(opener, req, data=data, timeout=5)
    requests.sessions.Session.send = send
    urllib.request.OpenerDirector.open = open_
    import httpx
    original_httpx_send=httpx.Client.send
    def httpx_send(client,request,**kw):
        gate(str(request.url),request.method)
        return original_httpx_send(client,request,**kw)
    httpx.Client.send=httpx_send
    try:
        if kind == 'pygooglenews':
            from pygooglenews import GoogleNews
            result = GoogleNews().search(value, when='4d')
            entries = result['entries']
            result = [{'title': x.get('title'), 'url':x.get('link'), 'date':x.get('published'), 'source':x.get('source')} for x in entries]
        elif kind == 'gnews':
            from gnews import GNews
            result = GNews(max_results=1, period='4d', max_retries=0).get_news(value)
        elif kind == 'decoder':
            from googlenewsdecoder import gnewsdecoder
            result = gnewsdecoder(value, interval=None, timeout=5)
        elif kind == 'decoder_probe':
            import httpx
            from googlenewsdecoder._parse import params_page_url
            article_id=urllib.parse.urlsplit(value).path.split('/')[-1]
            url=params_page_url(article_id,value)
            response=httpx.get(url,timeout=5,follow_redirects=False)
            result={'url':str(response.url),'status':response.status_code,'bytes':len(response.content),'has_signature_attributes':'data-n-a-sg' in response.text}
        elif kind == 'publisher':
            response=requests.get(value, timeout=5)
            response.raise_for_status()
            from bs4 import BeautifulSoup
            soup=BeautifulSoup(response.text[:3000000],'html.parser')
            dates=[]
            for tag in soup.find_all('meta'):
                key=(tag.get('property') or tag.get('name') or tag.get('itemprop') or '').lower()
                if key in ['article:published_time','datepublished','date','pubdate','publication_date','date.created']:
                    dates.append({'key':key,'date':tag.get('content')})
            for tag in soup.find_all('script',type='application/ld+json'):
                def visit(obj):
                    if isinstance(obj,dict):
                        if obj.get('datePublished'): dates.append({'key':'jsonld:datePublished','date':obj['datePublished']})
                        for x in obj.values(): visit(x)
                    elif isinstance(obj,list):
                        for x in obj:visit(x)
                try: visit(json.loads(tag.string or tag.get_text()))
                except Exception: pass
            # Page-visible date is evidence only, never invented from URL paths.
            visible=[x.strip() for x in re.findall(r'.{0,40}March\s+5,?\s+2026.{0,80}',soup.get_text(' ',strip=True),re.I)]
            result={'url':response.url,'status':response.status_code,'dates':dates,'visible_stale_date':visible[:3]}
        else: raise ValueError(kind)
        queue.put({'status':'ok','result':result})
    except Exception as e: queue.put({'status':'error','error':type(e).__name__+': '+str(e)[:300]})

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--deps',action='append',required=True)
    parser.add_argument('--cutoff',required=True); parser.add_argument('--csv',required=True); parser.add_argument('--out',required=True)
    args=parser.parse_args(); start=time.monotonic()
    state_path=args.out+'.state';pathlib.Path(state_path).write_text(json.dumps({'counter':0,'stamps':{},'trace':[]}))
    counter=FileCounter(state_path);stamps=FileStamps(state_path);trace=FileTrace(state_path)
    cutoff=dt.datetime.fromisoformat(args.cutoff); window=cutoff-dt.timedelta(days=4)
    records=list(csv.DictReader(open(args.csv)))
    symbols=['GRC','NGVT','JOE','VIR','STGW','UNFI','ANIX','KROS','BCYC','CYPH','BNED','PBYI']
    output={'cutoff':cutoff.isoformat(),'window_start':window.isoformat(),'sample':symbols,'results':[],'publisher_checks':[], 'decoder_checks':[],'versions':{'gnews':'0.8.3','pygooglenews':'0.1.3'}}
    out=pathlib.Path(args.out);out.parent.mkdir(parents=True,exist_ok=True)
    def save():
        output['http_attempts']=counter.value;output['elapsed_seconds']=time.monotonic()-start;output['http_trace']=list(trace)
        temp=out.with_suffix('.tmp');temp.write_text(json.dumps(output,indent=2));temp.replace(out)
    def run(kind,value):
        if time.monotonic()-start>470:return {'status':'stage_deadline'}
        queue=FileQueue(args.out+'.worker');pathlib.Path(queue.path).unlink(missing_ok=True)
        process=mp.Process(target=child,args=(kind,value,args.deps,counter,stamps,trace,queue))
        before=counter.value; process.start();process.join(10)
        if process.is_alive():
            import signal
            os.killpg(process.pid,signal.SIGKILL);process.join(1);result={'status':'wall_timeout'}
        else:
            try:result=queue.get(timeout=.5)
            except Exception:result={'status':'worker_exited','exitcode':process.exitcode}
        result['http_attempts']=counter.value-before
        return result
    for i,symbol in enumerate(symbols):
        if counter.value>=35:break # Reserve original publisher/date and resolver tests.
        company=next(x['Company'] for x in records if x['Ticker']==symbol)
        query='"'+normalize(company)+'"'
        row={'symbol':symbol,'company':company,'query':query,'gnews':run('gnews',query)}
        if i<6:row['pygooglenews']=run('pygooglenews',query)
        output['results'].append(row);save();print('CHECKPOINT',symbol,counter.value,round(time.monotonic()-start),flush=True)
    known=[
      ('VIR','https://ca.investing.com/news/stock-market-news/vir-biotechnology-stock-hits-52week-high-at-1196-usd-93CH-4873947'),
      ('NGVT','https://simplywall.st/stocks/us/materials/nyse-ngvt/ingevity/news/ingevity-ngvt-just-gave-investors-something-to-think-about'),
      ('KROS','https://www.marketbeat.com/instant-alerts/analyst-keros-therapeutics-nasdaq-kros-raised-to-sell-at-wall-street-zen-2026-10-10/'),
      ('JOE','https://www.businesswire.com/news/home/20261012478634/en/The-St.-Joe-Company-Provides-Preliminary-Update-on-Northwest-Florida-Properties-Post-Hurricane-Isaias'),
      ('VIR_STALE','https://stocktwits.com/news-articles/markets/equity/why-did-vir-biotechnology-stock-surge-after-hours-today/cZRvizgR4zI')]
    for symbol,url in known:
        output['publisher_checks'].append({'symbol':symbol,'url':url,**run('publisher',url)});save();print('PUBLISHER',symbol,counter.value,flush=True)
    # Test a documented keyless resolver on two generic plausible titles.
    for row in output['results']:
        if len(output['decoder_checks'])>=2:break
        raw=row.get('pygooglenews',{}).get('result',[])
        candidate=next((x for x in raw if row['symbol'] in x.get('title','') and not re.search(r'quote|forecast|price prediction',x.get('title',''),re.I)),None)
        if candidate and counter.value<46:
            decoded=run('decoder',candidate['url']); entry={'symbol':row['symbol'],'discovery':candidate,'decoded':decoded}
            final=decoded.get('result',{}).get('decoded_url')
            if final and counter.value<50:entry['publisher']=run('publisher',final)
            output['decoder_checks'].append(entry);save();print('DECODE',row['symbol'],counter.value,flush=True)
    save()
    output['not_searched']=symbols[len(output['results']):]
    save()
if __name__=='__main__':main()
