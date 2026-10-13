"""Three bounded keyless DDGS exact-title fallback queries; previous date evidence reused."""
import multiprocessing as mp,json,time,pathlib,queue,urllib.parse
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/evidence/keyless_open_news_title_fallback_2026-10-12.json'
QUERIES=[('NGVT','Ingevity (NGVT) Just Gave Investors Something To Think About','simplywall.st'),('JOE','The St. Joe Company Provides Preliminary Update on Northwest Florida Properties Post Hurricane Isaias','businesswire.com'),('VIR_STALE','Why Did Vir Biotechnology Stock Surge 60% After-Hours Today?','stocktwits.com')]
def worker(q,query):
 try:
  from ddgs import DDGS
  rows=DDGS(timeout=5).text(query,max_results=3)
  q.put({'status':'completed','result':list(rows)[:3]})
 except Exception as e:q.put({'status':'error','error':type(e).__name__+': '+str(e)[:400]})
def canonical(url):
 p=urllib.parse.urlparse(url);return p.netloc.lower().removeprefix('www.')+p.path.rstrip('/').lower()
def main():
 prior=json.loads((ROOT/'docs/evidence/keyless_open_news_test_2026-10-12.json').read_text());start=time.monotonic();d={'start':prior['start'],'cutoff':prior['cutoff'],'strategy':'DDGS.text exact full headline plus original publisher site restriction; only three queries','limits':{'query_seconds':8,'stage_seconds':90,'maximum_queries':3},'http_counts':'native DDGS HTTP calls opaque; bounded by disposable-process deadline','records':[]}
 for ticker,title,host in QUERIES:
  query='"'+title+'" site:'+host
  time.sleep(1);q=mp.Queue();p=mp.Process(target=worker,args=(q,query));beg=time.monotonic();p.start();p.join(8)
  if p.is_alive():p.terminate();p.join(1);r={'status':'wall_timeout','result':[]}
  else:
   try:r=q.get(timeout=.2)
   except queue.Empty:r={'status':'worker_exit','exitcode':p.exitcode,'result':[]}
  control=next(x['result'] for x in prior['records'] if x['operation']=='article' and x['ticker']==ticker)
  accepted=[]
  for row in r.get('result',[]):
   url=row.get('href') or row.get('url') or ''
   row['exact_known_url_match']=canonical(url)==canonical(control['url'])
   if row['exact_known_url_match']:
    row['publication_validation']='Reused previous HTTP200 original JSON-LD datePublished, no new article fetch'
    row['verified_original_publication']=control.get('publish_date')
    row['eligible_in_fixed_window']=control['strict_window_verified']
    accepted.append(row)
  r.update({'ticker':ticker,'query':query,'seconds':round(time.monotonic()-beg,3),'known_control_url':control['url'],'matched_known_original_urls':len(accepted),'fresh_validated_matches':sum(bool(a['eligible_in_fixed_window']) for a in accepted)})
  d['records'].append(r);d['elapsed_seconds']=round(time.monotonic()-start,3);OUT.write_text(json.dumps(d,indent=2));print(ticker,r['status'],len(r.get('result',[])),r['matched_known_original_urls'],flush=True)
 d['complete']=True;OUT.write_text(json.dumps(d,indent=2))
if __name__=='__main__':mp.set_start_method('spawn');main()
