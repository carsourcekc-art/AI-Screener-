"""Two official historical short-interest snapshots, bounded requests."""
import csv,gzip,io,json,re,time,urllib.request,urllib.parse
from pathlib import Path
from datetime import datetime,timezone
OUT=Path('outputs/parallel-short');OUT.mkdir(parents=True,exist_ok=True)
DEADLINE=time.monotonic()+45
URL='https://www.finra.org/finra-data/browse-catalog/equity-short-interest/files'
def get(url,name):
 req=urllib.request.Request(url,headers={'User-Agent':'AI-Screener/1.0','Accept':'*/*'})
 with urllib.request.urlopen(req,timeout=min(8,max(.1,DEADLINE-time.monotonic()))) as response:
  data=response.read(7_000_001)
  if len(data)>7_000_000:raise ValueError('response size limit')
 with gzip.open(OUT/(name+'.gz'),'wb') as f:f.write(data)
 return data.decode('utf-8-sig')
report={'status':'BLOCKED','definition':'same midmonth settlement in previous calendar month, not previous reporting cycle','benchmark_asof':'2026-10-01T07:53:00Z','retrieved_at':datetime.now(timezone.utc).isoformat(),'values':{}}
try:
 links={}
 for month in ('09','08'):
  query=urllib.parse.urlencode({'custom_month[month]':month,'custom_year[year]':'0'})
  page=get(URL+'?'+query,'links_'+month)
  stamps=re.findall(r'https://cdn\.finra\.org/equity/otcmarket/biweekly/shrt(\d{8})\.csv',page)
  links[month]=stamps
 report['published_links']=links
 if '20260915' not in links['09'] or '20260814' not in links['08']:raise ValueError('Required official historical links absent')
 sets=[]
 for stamp in ('20260915','20260814'):
  url='https://cdn.finra.org/equity/otcmarket/biweekly/shrt'+stamp+'.csv'
  raw=get(url,'short_'+stamp)
  dialect=csv.Sniffer().sniff(raw[:4000],delimiters=',|\t')
  sets.append({r['symbolCode']:r for r in csv.DictReader(io.StringIO(raw),dialect=dialect) if r.get('symbolCode')})
 for symbol,row in sets[0].items():
  if symbol not in sets[1]:continue
  a=float(row['currentShortPositionQuantity']);b=float(sets[1][symbol]['currentShortPositionQuantity'])
  report['values'][symbol]={'current':a,'previous_month':b,'change_pct':100*(a-b)/b if b>0 else None,'current_settlement':'2026-09-15','previous_month_settlement':'2026-08-14','current_source_url':'https://cdn.finra.org/equity/otcmarket/biweekly/shrt20260915.csv','previous_source_url':'https://cdn.finra.org/equity/otcmarket/biweekly/shrt20260814.csv','publication_dates':['2026-09-24','2026-08-25']}
 report['status']='SOURCE_AND_CALCULATION_TESTED_NOT_FINVIZ_PARITY'
except Exception as e:report['error']=type(e).__name__+': '+str(e)
(OUT/'report.json').write_text(json.dumps(report))
print(json.dumps({k:v for k,v in report.items() if k!='values'}));print('matched_source_symbols',len(report['values']))
