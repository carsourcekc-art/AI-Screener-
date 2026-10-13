import sys,json,time,re,urllib.request,signal,gzip
from pathlib import Path
from datetime import datetime,timezone
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'diagnostics/.edgartools_test_env'))
from edgar.ownership import Form4
import edgar.entity.submissions as submissions
from importlib.metadata import version
source=(root/'collectors/smcolab_extended.py').read_text();identity='AI-Screener/1.0 '+re.search(r"SEC_CONTACT_EMAIL[^\n]*?['\"]([^'\"]+@[^'\"]+)['\"]",source).group(1)
ep=root/'docs/evidence/keyless_insider_source_test_2026-10-12.json';e=json.loads(ep.read_text());filing=next(f for f in e['independent_xml_checks'][0]['filings'] if f['rows']);doc=json.loads(next((root/'diagnostics/.keyless_insider_cache/insider_form4_documents').glob('0000042682_'+filing['accession'].replace('-','')+'_*.json')).read_text());calls=[]
def limited_download(url,*args,**kwargs):
 if calls or not url.startswith('https://data.sec.gov/submissions/CIK'):raise RuntimeError('additional library request rejected')
 row={'url':url,'purpose':'edgartools reporting-owner classification'};calls.append(row);start=time.monotonic()
 def alarm(*args):raise TimeoutError('8 second wall limit')
 old=signal.signal(signal.SIGALRM,alarm);signal.setitimer(signal.ITIMER_REAL,8)
 try:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':identity}),timeout=8) as r:
   raw=r.read(2*1024*1024);raw=gzip.decompress(raw) if r.headers.get('Content-Encoding')=='gzip' else raw;payload=json.loads(raw);row['http_status']=r.status
  return payload
 except Exception as ex:row['error_type']=type(ex).__name__;raise
 finally:row['elapsed_seconds']=round(time.monotonic()-start,3);signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)
submissions.download_json=limited_download
start=time.monotonic()
try:
 obj=Form4.parse_xml(doc['xml']);matches=obj.non_derivative_table.transactions.data;matches=matches[matches['Code'].isin(['P','S'])].to_dict('records');expected=filing['rows'][0]
 result={'package':'edgartools','version':version('edgartools'),'setup':'isolated installation completed within 45-second bound','accession':filing['accession'],'url':filing['url'],'parsed_issuer_cik':str(obj.issuer.cik),'parsed_issuer_name':obj.issuer.name,'parsed_non_derivative_ps_rows':[{'code':str(x['Code']),'date':str(x['Date']),'shares':float(x['Shares']),'price':float(x['Price'])} for x in matches],'matches_expected_sale':len(matches)==1 and float(matches[0]['Shares'])==expected['shares'] and float(matches[0]['Price'])==expected['price'],'default_cached_parse_limitation':'First offline attempt raised IdentityNotSetError because library implicitly fetched reporter submissions. Second attempt supplied controlled declared SEC identity and allowed exactly one bounded reporter JSON fetch. No mock transaction fields.'}
except Exception as ex:result={'package':'edgartools','version':version('edgartools'),'error_type':type(ex).__name__,'matches_expected_sale':False}
result['elapsed_seconds']=round(time.monotonic()-start,3);result['controlled_network_calls']=calls;result['recommendation']='Useful bounded independent parser if reporter lookups are cached/gated; no complete-window, amendment or ownership-denominator acceptance yet.'
e['library_check']=result;e['requests'].extend(calls);e['actual_requests']=len(e['requests']);e['finished_at_utc']=datetime.now(timezone.utc).isoformat();e['method_notes']=[x for x in e['method_notes'] if not x.startswith('edgartools not')];ep.write_text(json.dumps(e,indent=2,allow_nan=False)+'\n');print(json.dumps(result,indent=2))
