"""Credential presence and endpoint access checks; never log credentials."""
import json,os,time
from datetime import datetime,timezone,timedelta
from pathlib import Path
import urllib.request,urllib.parse,urllib.error

def main():
    raw=json.loads(os.environ.pop('PROBE_SECRETS','{}'))
    secrets={k.upper():v for k,v in raw.items() if v}
    groups={'fmp':['FMP_API_KEY','FMP_API','FMP'],'finnhub':['FINNHUB_API_KEY','FINNHUB_API','FINNHUB'],'tavily':['TAVILY_API_KEY','TAVILY_API','TAVILY']}
    keys={p:next((secrets[n] for n in names if n in secrets),'') for p,names in groups.items()}
    report={'started_at':datetime.now(timezone.utc).isoformat(),'configured':{p:bool(k) for p,k in keys.items()},'secret_names':sorted(k for k in secrets if k!='GITHUB_TOKEN'),'requests':[]}
    out=Path('outputs/api-priority-preflight')/os.environ['GITHUB_RUN_ID'];out.mkdir(parents=True,exist_ok=True)
    def save(): (out/'access.json').write_text(json.dumps(report,indent=2))
    def clean(value):
        text=json.dumps(value)
        for secret in secrets.values():text=text.replace(secret,'[REDACTED]')
        return json.loads(text)
    def req(provider,endpoint,params=None,body=None):
        if not keys[provider]:return
        row={'provider':provider,'endpoint':endpoint};report['requests'].append(row);save()
        headers={'User-Agent':'AI-Screener provider access probe/1.0','Content-Type':'application/json'}
        params=dict(params or {})
        if provider=='fmp':params['apikey']=keys[provider]
        if provider=='finnhub':headers['X-Finnhub-Token']=keys[provider]
        if provider=='tavily':headers['Authorization']='Bearer '+keys[provider]
        url=endpoint+('?' +urllib.parse.urlencode(params) if params else '')
        try:
            request=urllib.request.Request(url,headers=headers,data=json.dumps(body).encode() if body else None)
            try:response=urllib.request.urlopen(request,timeout=12)
            except urllib.error.HTTPError as exc:response=exc
            payload=json.loads(response.read(2000000))
            row.update(http_status=response.code,quota_headers={k:v for k,v in response.headers.items() if any(s in k.lower() for s in ['ratelimit','rate-limit','retry-after','quota'])})
            if isinstance(payload,dict):payload={k:v for k,v in payload.items() if k not in ['summary','description','content']}
            if isinstance(payload,list):payload=[{k:v for k,v in x.items() if k not in ['summary','description','content']} if isinstance(x,dict) else x for x in payload[:200]]
            row['response']=clean(payload)
            row['status']='OK' if response.code==200 and not (isinstance(payload,dict) and (payload.get('error') or payload.get('Error Message'))) else 'FAILED'
        except Exception as exc:row.update(status='FAILED',error_type=type(exc).__name__)
        save();time.sleep(1.15)
    lo=(datetime.now(timezone.utc)-timedelta(days=28)).date().isoformat();hi=datetime.now(timezone.utc).date().isoformat()
    for ep,params in [('profile',{'symbol':'DOCS'}),('analyst-estimates',{'symbol':'DOCS','period':'quarter','limit':2}),('grades-consensus',{'symbol':'DOCS'}),('earnings',{'symbol':'DOCS','limit':2}),('news/stock',{'symbols':'DOCS','limit':3})]:req('fmp','https://financialmodelingprep.com/stable/'+ep,params)
    for ep,params in [('stock/profile2',{'symbol':'DOCS'}),('stock/metric',{'symbol':'DOCS','metric':'all'}),('stock/earnings',{'symbol':'DOCS','limit':4}),('stock/recommendation',{'symbol':'DOCS'}),('company-news',{'symbol':'DOCS','from':lo,'to':hi}),('stock/insider-transactions',{'symbol':'DOCS','from':lo,'to':hi}),('calendar/earnings',{'symbol':'DOCS','from':hi,'to':(datetime.now(timezone.utc)+timedelta(days=100)).date().isoformat()})]:req('finnhub','https://finnhub.io/api/v1/'+ep,params)
    req('tavily','https://api.tavily.com/usage')
    report['ended_at']=datetime.now(timezone.utc).isoformat();save()
    print(json.dumps({'path':str(out),'configured':report['configured'],'results':[{k:r.get(k) for k in ['provider','endpoint','status','http_status','error_type']} for r in report['requests']]}))

if __name__=='__main__': main()
