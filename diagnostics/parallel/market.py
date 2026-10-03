"""Read-only historical SIP AH probe: 4 requests / 45s max, complete-or-null."""
import os,json,gzip,time,urllib.request,urllib.parse
from pathlib import Path
OUT=Path('outputs/parallel-market');OUT.mkdir(parents=True,exist_ok=True)
SYMS=['WTTR','CRCT','LTRX','FEIM','QMCO','RDVT','TKNO','INSW','SG','HZO']
end=time.monotonic()+45
params={'symbols':','.join(SYMS),'start':'2026-09-30T20:00:00Z','end':'2026-10-01T00:00:00Z','feed':'sip','limit':10000,'sort':'asc'}
records={s:[] for s in SYMS};pages=[];complete=False
for i in range(4):
 if time.monotonic()>end:break
 key=os.environ.get('APCA_API_KEY_ID') or os.environ.get('ALPACA_API_KEY') or os.environ.get('ALPACA_API_KEY_ID')
 secret=os.environ.get('APCA_API_SECRET_KEY') or os.environ.get('ALPACA_SECRET_KEY') or os.environ.get('ALPACA_API_SECRET_KEY')
 req=urllib.request.Request('https://data.alpaca.markets/v2/stocks/trades?'+urllib.parse.urlencode(params),headers={'APCA-API-KEY-ID':key,'APCA-API-SECRET-KEY':secret})
 with urllib.request.urlopen(req,timeout=min(10,max(1,end-time.monotonic()))) as r:body=r.read(10000000)
 gzip.open(OUT/f'ah_trades_{i}.gz','wb').write(body);data=json.loads(body)
 for s,rows in data.get('trades',{}).items():records[s]+=rows
 token=data.get('next_page_token');pages.append({'page':i,'records':sum(len(x) for x in data.get('trades',{}).values()),'has_more':bool(token)})
 if not token:complete=True;break
 params['page_token']=token
(OUT/'manifest.json').write_text(json.dumps({'complete':complete,'pages':pages,'symbols':{s:len(x) for s,x in records.items()}},indent=2))
print(json.dumps({'complete':complete,'pages':pages,'symbols':{s:len(x) for s,x in records.items()}}))
