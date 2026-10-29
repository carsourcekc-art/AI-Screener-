import os,json,time,re,urllib.request,urllib.parse,urllib.error
from datetime import datetime,timezone,timedelta
from pathlib import Path

S=json.loads(os.environ.pop('AUDIT_SECRETS_JSON','{}'))
aliases={'alpaca':['ALPACA_API_KEY'],'alpha_vantage':['ALPHAVANTAGE','ALPHA_VANTAGE','ALPHA_VANTAGE_API_KEY'],'newsdata':['newsdataio','NEWSDATA_API_KEY'],'marketaux':['marketauxcom','MARKETAUX_API_TOKEN'],'gnews':['gnewsio','GNEWS_API_KEY'],'parallel':['PARALLEL_API_KEY'],'tavily':['TAVILY_API_KEY'],'linkup':['LINKUP_API_KEY'],'gemini':['GEMINI_API_KEY'],'fmp':['FMP_API_KEY'],'finnhub':['FINNHUB_API_KEY','FINNHUB']}
def key(p):
    return next((v for a in aliases[p] for n,v in S.items() if n.upper()==a.upper() and v),'')
def named(n): return next((v for k,v in S.items() if k.upper()==n.upper()),'')
def clean(x):
    t=str(x)
    for v in sorted(S.values(),key=len,reverse=True):
        if v:t=t.replace(v,'[REDACTED]')
    return t[:1800]
now=datetime.now(timezone.utc); start=(now-timedelta(days=28)).isoformat(); end=(now-timedelta(minutes=20)).isoformat()
out=Path('outputs/provider-audit')/os.environ.get('GITHUB_RUN_ID','local');out.mkdir(parents=True,exist_ok=True)
report={'run_id':os.environ.get('GITHUB_RUN_ID'),'started_at':now.isoformat(),'secret_names':sorted(n for n,v in S.items() if v and n!='github_token'),'providers':{},'tests':[],'scope':'Bounded provider capability test. News results are candidates, not imported or publisher verified. Counts measure returned records, not filled screener fields. Never saved secret values.'}
known={a.upper() for arr in aliases.values() for a in arr}|{'ALPACA_SECRET_KEY','GITHUB_TOKEN'}
report['unmapped_secret_names']=[n for n,v in S.items() if v and n.upper() not in known]
for p,aa in aliases.items():
    names=[n for n,v in S.items() if v and n.upper() in {a.upper() for a in aa}]
    report['providers'][p]={'configured':bool(key(p)) and (p!='alpaca' or bool(named('ALPACA_SECRET_KEY'))),'key_names':names,'unique_keys':len(set(S[n] for n in names))}
report['configured_provider_count']=sum(v['configured'] for v in report['providers'].values())
report['credential_secret_count']=sum(bool(v) and n.upper()!='GITHUB_TOKEN' for n,v in S.items())
def save():
    (out/'report.json').write_text(json.dumps(report,indent=2))
save()
def call(p,label,url,params=None,body=None,headers=None,result_key=None):
    row={'provider':p,'test':label,'endpoint':url,'started_at':datetime.now(timezone.utc).isoformat()};report['tests'].append(row);save()
    if not report['providers'][p]['configured']:
        row['status']='SKIPPED_NO_CREDENTIAL';save();return None
    data=json.dumps(body).encode() if body is not None else None
    h=dict(headers or {});h['User-Agent']='AI-Screener bounded provider audit/1.0'
    if data:h['Content-Type']='application/json'
    req=urllib.request.Request(url+('?' +urllib.parse.urlencode(params) if params else ''),data=data,headers=h)
    try:
        try:r=urllib.request.urlopen(req,timeout=12)
        except urllib.error.HTTPError as e:r=e
        row['http_status']=r.code
        row['quota_headers']={k:v for k,v in r.headers.items() if any(s in k.lower() for s in ['ratelimit','rate-limit','retry-after','credit','quota'])}
        raw=r.read(1500000)
        try:payload=json.loads(raw)
        except Exception:row['status']='NON_JSON_RESPONSE';save();return None
        errors=[]
        if isinstance(payload,dict):
            for k in ['error','errors','Information','Note','Error Message']:
                if payload.get(k):errors.append(clean(json.dumps(payload[k])))
            if payload.get('status')=='error':errors.append(clean(json.dumps(payload.get('results'))))
        if row['http_status']>=400 or errors:
            row['error_messages']=errors or [clean(json.dumps(payload))]
            msg=' '.join(row['error_messages']).lower()
            row['status']='QUOTA_OR_RATE_LIMIT' if row['http_status']==429 or any(x in msg for x in ['rate limit','quota','25 requests','request limit','credits exhausted']) else 'AUTH_FAILED' if row['http_status']==401 else 'ACCESS_OR_REQUEST_ERROR'
            save();return None
        items=payload.get(result_key,[]) if isinstance(payload,dict) and result_key else payload
        row['status']='RETURNED_DATA' if items else 'EMPTY_RESPONSE'
        row['record_count']=len(items) if isinstance(items,(list,dict)) else 1
        if isinstance(items,list):
            fields=['symbol','title','headline','url','link','created_at','published_at','publishedAt','pubDate','publish_date','fiscalDateEnding','reportedDate','reportedEPS','estimatedEPS','surprisePercentage','date','epsAvg','consensus','period','strongBuy','buy','hold','sell','strongSell']
            row['sample']=[{k:x[k] for k in fields if k in x} for x in items[:10] if isinstance(x,dict)]
        row['response_keys']=list(payload)[:40] if isinstance(payload,dict) else []
        if isinstance(payload,dict) and 'meta' in payload:row['metadata']=json.loads(clean(json.dumps(payload['meta']))) if len(json.dumps(payload['meta']))<1200 else 'omitted'
        save();return payload
    except Exception as e:
        row['status']='NETWORK_OR_PARSE_ERROR';row['error_type']=type(e).__name__;save();return None

ah={'APCA-API-KEY-ID':key('alpaca'),'APCA-API-SECRET-KEY':named('ALPACA_SECRET_KEY')}
symbols='AMC,DOCS,SND,UGP,AWF'
p=call('alpaca','SIP daily OHLCV and trade counts for five baseline tickers','https://data.alpaca.markets/v2/stocks/bars',{'symbols':symbols,'timeframe':'1Day','start':'2026-10-27T04:00:00Z','end':'2026-10-28T03:59:59Z','feed':'sip','limit':100},headers=ah,result_key='bars')
if p:report['tests'][-1]['values']=p.get('bars');save()
call('alpaca','28 day news for five baseline tickers','https://data.alpaca.markets/v1beta1/news',{'symbols':symbols,'start':start,'end':end,'limit':50,'include_content':'false'},headers=ah,result_key='news')
call('marketaux','28 day ticker tagged financial news','https://api.marketaux.com/v1/news/all',{'api_token':key('marketaux'),'symbols':symbols,'language':'en','limit':3,'published_after':start,'published_before':end},result_key='data')
call('gnews','28 day company news','https://gnews.io/api/v4/search',{'apikey':key('gnews'),'q':'"AMC Entertainment" OR "Doximity" OR "Smart Sand"','lang':'en','max':10,'from':start,'to':end},result_key='articles')
call('newsdata','Recent market news company query','https://newsdata.io/api/1/market',{'apikey':key('newsdata'),'q':'"AMC Entertainment" OR "Doximity" OR "Smart Sand"','language':'en'},result_key='results')
call('parallel','Company news web search','https://api.parallel.ai/v1/search',body={'objective':'Find recent company news for AMC Entertainment (AMC), Doximity (DOCS) and Smart Sand (SND), with original publication dates and publisher URLs.','search_queries':['AMC Entertainment Doximity Smart Sand October 2026 company news'],'mode':'fast','max_results':5,'max_chars_total':3000},headers={'x-api-key':key('parallel')},result_key='results')
call('tavily','Company news search','https://api.tavily.com/search',body={'query':'AMC Entertainment Doximity Smart Sand company news','search_depth':'basic','topic':'news','max_results':5,'include_raw_content':False,'include_answer':False,'auto_parameters':False},headers={'Authorization':'Bearer '+key('tavily')},result_key='results')
call('linkup','Company news search','https://api.linkup.so/v1/search',body={'q':'AMC Entertainment Doximity Smart Sand company news October 2026','depth':'standard','outputType':'searchResults'},headers={'Authorization':'Bearer '+key('linkup')},result_key='results')
av_stop=False
for fn,sym,label,rk in [('EARNINGS','HSHP','EPS surprise and quarterly actual versus estimate','quarterlyEarnings'),('OVERVIEW','DOCS','Fundamental field coverage',None),('NEWS_SENTIMENT','AMC','News availability','feed')]:
    if av_stop:break
    if report['providers']['alpha_vantage']['configured'] and any(t['provider']=='alpha_vantage' for t in report['tests']):time.sleep(13)
    pa={'function':fn,'apikey':key('alpha_vantage')};pa['tickers' if fn=='NEWS_SENTIMENT' else 'symbol']=sym
    if fn=='NEWS_SENTIMENT':pa.update(limit=10,sort='LATEST')
    p=call('alpha_vantage',label,'https://www.alphavantage.co/query',pa,result_key=rk)
    if p and fn=='OVERVIEW':report['tests'][-1]['values']={k:p.get(k) for k in ['Symbol','Name','Sector','Industry','SharesOutstanding','EPS','RevenueTTM','AnalystTargetPrice','QuarterlyRevenueGrowthYOY','QuarterlyEarningsGrowthYOY']};save()
    av_stop=report['tests'][-1]['status'] in ['QUOTA_OR_RATE_LIMIT','AUTH_FAILED']
call('gemini','List accessible summarization models without generating text','https://generativelanguage.googleapis.com/v1beta/models',headers={'x-goog-api-key':key('gemini')},result_key='models')
call('fmp','Quarterly EPS estimates','https://financialmodelingprep.com/stable/analyst-estimates',{'apikey':key('fmp'),'symbol':'DOCS','period':'quarter','limit':2})
call('finnhub','Analyst rating counts','https://finnhub.io/api/v1/stock/recommendation',{'token':key('finnhub'),'symbol':'DOCS'})
report['ended_at']=datetime.now(timezone.utc).isoformat();report['actual_requests']=sum(t['status']!='SKIPPED_NO_CREDENTIAL' for t in report['tests']);save()
print(json.dumps({'run_id':report['run_id'],'configured_provider_count':report['configured_provider_count'],'credential_secret_count':report['credential_secret_count'],'secret_names':report['secret_names'],'unmapped_secret_names':report['unmapped_secret_names'],'results':[{k:t.get(k) for k in ['provider','test','status','record_count','error_messages','quota_headers']} for t in report['tests']]}))
