"""One controlled parser dependency repair continuation; prior evidence preserved."""
import json,time,multiprocessing as mp,pathlib,queue
from open_news_keyless_test import child,ROOT
OUT=ROOT/'docs/evidence/keyless_open_news_repair_test_2026-10-12.json'
def main():
 start=time.monotonic();prior=json.loads((ROOT/'docs/evidence/keyless_open_news_test_2026-10-12.json').read_text()); records=[]
 d={'repair':'selectolax==0.4.12 to preserve legacy parser and meet declared >=0.4.12; gnewsdecoder current symbol','setup_note':'Initial0.4.6 pin conflicted with declared minimum; corrected to0.4.12 before any live call. No proxy/browser/LLM.','start':prior['start'],'cutoff':prior['cutoff'],'records':records,'limits':{'operation_seconds':8,'stage_seconds':70,'logical_attempts':6}}
 def run(op,ticker,args):
  if time.monotonic()-start>65:return None
  time.sleep(1);q=mp.Queue();p=mp.Process(target=child,args=(q,op,args));beg=time.monotonic();p.start();p.join(8)
  if p.is_alive():p.terminate();p.join(1);r={'status':'wall_timeout'}
  else:
   try:r=q.get(timeout=.2)
   except queue.Empty:r={'status':'worker_exit','exitcode':p.exitcode}
  r.update({'operation':op,'ticker':ticker,'input':args,'elapsed_seconds':round(time.monotonic()-beg,3)});records.append(r);d['elapsed_seconds']=round(time.monotonic()-start,3);OUT.write_text(json.dumps(d,indent=2));print(ticker,op,r['status'],r.get('result',{}).get('success'),flush=True);return r
 for ticker in ['BNED','ANIX','BCYC']:
  a=next(x for x in prior['records'] if x['operation']=='google' and x['ticker']==ticker)['result'][0]
  r=run('decoder_repair',ticker,{'url':a['url'],'title':a['title']})
  if r and (r.get('result') or {}).get('decoded_url'):run('article',ticker,{'url':r['result']['decoded_url'],'kind':'repaired_live_discovery'})
 d['complete']=True;d['elapsed_seconds']=round(time.monotonic()-start,3);OUT.write_text(json.dumps(d,indent=2))
if __name__=='__main__':mp.set_start_method('spawn');main()
