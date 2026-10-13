import ast,csv,json,re,time,urllib.request,urllib.error,sys,gzip,signal,shutil,hashlib
import xml.etree.ElementTree as ETree
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime,timezone
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from collectors.insider_access import InsiderDocumentCache
from collectors.insider_amendments import reconcile_verified_history
source=(ROOT/'collectors/smcolab_extended.py').read_text()
tree=ast.parse(source)
names={'fetch_insider_data','_form4_raw_document','_form4_xml_root','_parse_form4_transactions','_xml_value','_filter_form4_transactions_by_date','_summarize_form4_transactions'}
funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
# Reuse the existing declared contact, without emitting it.
identity='AI-Screener/1.0 '+re.search(r"SEC_CONTACT_EMAIL[^\n]*?['\"]([^'\"]+@[^'\"]+)['\"]",source).group(1)
class HTTP:
 def __init__(self):self.calls=[];self.limit=50;self.deadline=time.monotonic()+420;self.payloads={}
 def get(self,url,headers=None,timeout=8,**kwargs):
  if len(self.calls)>=self.limit or time.monotonic()>=self.deadline:raise TimeoutError('probe request or time limit')
  start=time.monotonic(); row={'url':url};self.calls.append(row)
  if len(self.calls)>1:time.sleep(.18)
  def alarm(*args): raise TimeoutError('8 second hard request wall limit')
  old=signal.signal(signal.SIGALRM,alarm);signal.setitimer(signal.ITIMER_REAL,min(8,max(.1,self.deadline-time.monotonic())))
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers=headers or {}),timeout=min(8,timeout,max(.1,self.deadline-time.monotonic()))) as r:
    raw=r.read((8 if 'def14a' in url.lower() or 'grc-20260323' in url else 2)*1024*1024);raw=gzip.decompress(raw) if r.headers.get('Content-Encoding')=='gzip' else raw;body=raw.decode('utf8');status=r.status;response_url=r.url
  except urllib.error.HTTPError as e:body='';status=e.code;response_url=url
  except Exception as e:row.update(error_type=type(e).__name__,elapsed_seconds=round(time.monotonic()-start,3));raise
  finally:
   signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)
  if status==200:self.payloads[url]=body
  row.update(http_status=status,elapsed_seconds=round(time.monotonic()-start,3))
  return SimpleNamespace(ok=status==200,status_code=status,text=body,url=response_url,json=lambda:json.loads(body))
http=HTTP()
cache_root=ROOT/'diagnostics/.keyless_insider_cache'
if cache_root.exists():shutil.rmtree(cache_root)
shutil.copytree(ROOT.parent/'live_repair_cache/insider_form4_documents',cache_root/'insider_form4_documents',dirs_exist_ok=True)
cache=InsiderDocumentCache(cache_root)
map_response=http.get('https://www.sec.gov/files/company_tickers.json',headers={'User-Agent':identity})
mapping={r['ticker']:r['cik_str'] for r in map_response.json().values()}
symbols=('GRC','NGVT','ADX','ATII','LYTS','FCEL','STGW','VIR')
env={'np':np,'pd':pd,'re':re,'time':time,'requests':http,'_SEC_HTTP':http,'INSIDER_STAGE_DEADLINE':http.deadline,'safe_number':lambda x:pd.to_numeric(x,errors='coerce'),'output_symbol':lambda x:x,'SEC_TICKER_MAP':{s:{'SEC CIK':mapping[s]} for s in symbols},'SEC_HEADERS':{'User-Agent':identity,'Accept-Encoding':'gzip, deflate'},'TARGET_DATE_STR':'2026-10-12','INSIDER_LOOKBACK_DAYS':180,'INSIDER_MAX_FORM4_FILINGS':20,'INSIDER_MAX_FORM4_HISTORY_FILINGS':150,'_insider_document_cache':cache,'_insider_amendment_resolver':reconcile_verified_history}
exec(compile(ast.Module(body=funcs,type_ignores=[]),'<actual collector insider functions>','exec'),env)
rows={r['Ticker']:r for r in csv.DictReader(open(ROOT.parent/'latest_run/data/snapshots/evening/2026-10-09_evening_full.csv'))}
output={'decision_cutoff_utc':'2026-10-12T23:54:12.944591+00:00','intraday_guard':'The current collector checks filing dates only. This diagnostic independently checks required-manifest acceptance timestamps before declaring eligible results.','captured_at_utc':datetime.now(timezone.utc).isoformat(),'as_of_date':'2026-10-12','purpose':'bounded eight-issuer keyless source comparison; warm GRC/NGVT, six additional issuer samples; not full daily-run acceptance','request_cap':50,'retries':0,'timeout_seconds':8,'stage_budget_seconds':420,'probes':[]}
output.update(openinsider=[],independent_xml_checks=[],ownership_proxies=[],library_check={'edgartools':'not installed; actual collector tested directly to avoid replacing already working parser'})
def checkpoint():
 output['requests']=http.calls;output['actual_requests']=len(http.calls);output['verified_cache_hits']=cache.cache_hits;output['new_verified_documents_saved']=cache.documents_saved
 p=ROOT/'docs/evidence/keyless_insider_source_test_2026-10-12.json';p.write_text(json.dumps(output,indent=2,allow_nan=False)+'\n')
for sym in symbols:
 start=time.monotonic();r=rows[sym];data=env['fetch_insider_data'](sym,pd.to_numeric(r.get('Insider Ownership'),errors='coerce'),pd.to_numeric(r.get('Shares Outstanding'),errors='coerce'))
 clean={k:(None if isinstance(v,float) and not np.isfinite(v) else v) for k,v in data.items()};clean['elapsed_seconds']=round(time.monotonic()-start,3);output['probes'].append(clean)
 # Independent index manifest and acceptance timestamps; don't infer completeness from a flag alone.
 index_url=f'https://data.sec.gov/submissions/CIK{mapping[sym]:010d}.json'
 payload=http.payloads.get(index_url)
 if payload:
  recent=json.loads(payload)['filings']['recent'];required=[]
  for i,form in enumerate(recent['form']):
   if form in ('4','4/A') and '2026-04-15'<=recent['filingDate'][i]<='2026-10-12':
    required.append({'accession':recent['accessionNumber'][i],'document':recent['primaryDocument'][i],'form':form,'accepted_at':recent.get('acceptanceDateTime',['']*len(recent['form']))[i]})
  clean['recent_required_manifest']=required;clean['manifest_filing_count']=len(required)
  clean['accepted_after_cutoff']=[x['accession'] for x in required if x['accepted_at'] and x['accepted_at']>'2026-10-12T23:54:12.944591Z']
  clean['acceptance_guard_pass']=all(x['accepted_at'] and x['accepted_at']<='2026-10-12T23:54:12.944591Z' for x in required)
 print(sym,clean['Insider Activity Flag'],clean['elapsed_seconds'],flush=True);checkpoint()

# Independently read every eligible non-derivative P/S row from GRC/NGVT raw XML.
for sym in ('GRC','NGVT'):
 probe=next(x for x in output['probes'] if x['Yahoo Ticker']==sym); manifests=probe.get('recent_required_manifest',[])
 checked=[];totals={'buy_count':0,'sell_count':0,'buy_shares':0.,'sell_shares':0.,'buy_value':0.,'sell_value':0.}
 for m in manifests:
  cleanacc=m['accession'].replace('-','');envelopes=list(cache.directory.glob(f'{mapping[sym]:010d}_{cleanacc}_*.json'))
  if len(envelopes)!=1:continue
  doc=json.loads(envelopes[0].read_text());root=ETree.fromstring(doc['xml'])
  for n in root.iter():n.tag=n.tag.rsplit('}',1)[-1]
  rowscheck=[]
  for tx in root.findall('./nonDerivativeTable/nonDerivativeTransaction'):
   code=tx.findtext('transactionCoding/transactionCode');date=tx.findtext('transactionDate/value')
   if code not in ('P','S') or not date or not '2026-04-15'<=date<='2026-10-12':continue
   shares=float(tx.findtext('transactionAmounts/transactionShares/value'));price=float(tx.findtext('transactionAmounts/transactionPricePerShare/value'))
   side='buy' if code=='P' else 'sell';totals[side+'_count']+=1;totals[side+'_shares']+=shares;totals[side+'_value']+=shares*price
   rowscheck.append({'date':date,'code':code,'shares':shares,'price':price,'security':tx.findtext('securityTitle/value'),'name':root.findtext('./reportingOwner/reportingOwnerId/rptOwnerName')})
  checked.append({'accession':m['accession'],'url':doc['url'],'issuer_cik':int(root.findtext('issuer/issuerCik')),'rows':rowscheck})
 differences={}
 for side in ('buy','sell'):
  for field,label in [('count','Count'),('shares','Shares'),('value','Value')]:
   actual=probe.get(f'Insider {side.title()} {label} 180D');expected=totals[side+'_'+field]
   if actual is None or abs(actual-expected)>1e-6:differences[side+'_'+field]={'collector':actual,'independent':expected}
 output['independent_xml_checks'].append({'ticker':sym,'required':len(manifests),'checked':len(checked),'independent_totals':totals,'differences':differences,'all_manifest_documents_checked':len(manifests)==len(checked),'filings':checked});checkpoint()
# Small bounded public-table probes. These never substitute a top-N list for six-month history.
for url in ('http://openinsider.com/screener?s=GRC&fd=180&td=180&cnt=100','https://openinsider.com/screener?s=NGVT&fd=180&td=180&cnt=100','http://openinsider.com/NGVT'):
 try:
  resp=http.get(url,headers={'User-Agent':'Mozilla/5.0'});accs=re.findall(r'https?://(?:www\.)?sec\.gov/Archives/edgar/data/[^"<> ]+',resp.text)
  output['openinsider'].append({'url':url,'status':resp.status_code,'sec_links':accs[:5],'row_count_approx':resp.text.count('<tr'),'usable':bool(accs)})
 except Exception as e:output['openinsider'].append({'url':url,'error_type':type(e).__name__,'usable':False})
 checkpoint();print('OpenInsider completed',url,flush=True)
# Primary proxies: locate dated aggregate ownership; report scope, never overwrite current Yahoo field.
class TextExtractor(HTMLParser):
 def __init__(self):super().__init__();self.text=[]
 def handle_data(self,d):self.text.append(d.strip())
for sym,url in (('GRC','https://www.sec.gov/Archives/edgar/data/42682/000119312526118757/grc-20260323.htm'),('NGVT','https://www.sec.gov/Archives/edgar/data/1653477/000110465926029507/tmb-20260429xdef14a.htm')):
 try:
  response=http.get(url,headers={'User-Agent':identity});parser=TextExtractor();parser.feed(response.text);plain=' '.join(parser.text);match=re.search(r'(?:All )?(?:directors and executive officers|executive officers and directors) as a group',plain,re.I)
  snippets=[]
  for m in list(re.finditer(r'(?:directors and executive officers|executive officers and directors) as a group',plain,re.I))[:3]:snippets.append(plain[max(0,m.start()-200):m.end()+450])
  output['ownership_proxies'].append({'ticker':sym,'url':url,'http_status':response.status_code,'group_found':bool(match),'snippets':snippets,'current_field_replacement':'NOT ACCEPTED: dated proxy group beneficial ownership has different owner scope, exercisable award basis, and report date from current Yahoo ownership.'})
 except Exception as e:output['ownership_proxies'].append({'ticker':sym,'url':url,'error_type':type(e).__name__})
 checkpoint();print('Proxy completed',sym,flush=True)
if '--resume-one' in sys.argv:
 before=cache.cache_hits;start=time.monotonic();r=rows['FCEL'];res=env['fetch_insider_data']('FCEL',pd.to_numeric(r.get('Insider Ownership'),errors='coerce'),pd.to_numeric(r.get('Shares Outstanding'),errors='coerce'))
 res={k:(None if isinstance(v,float) and not np.isfinite(v) else v) for k,v in res.items()};res.update(elapsed_seconds=round(time.monotonic()-start,3),reused_documents=cache.cache_hits-before)
 output['resume_test']={'ticker':'FCEL','result':res,'purpose':'second bounded issuer pass preserves partial verified XML; no incomplete totals emitted'}
output['finished_at_utc']=datetime.now(timezone.utc).isoformat();checkpoint()
print('Finished requests',len(http.calls),'cache hits',cache.cache_hits,'saved',cache.documents_saved,flush=True)
