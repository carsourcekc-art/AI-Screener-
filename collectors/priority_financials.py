"""Fill only gaps with paced, measured APIs. No model calls or inferred data."""
from datetime import datetime,timezone
import gzip,json,math,os,time
from pathlib import Path
import pandas as pd
import requests
from .news_api_budget import NewsApiBudget

METRICS={'EPS (ttm)':'epsTTM','EV/EBITDA':'evEbitdaTTM',
         'Current Ratio':'currentRatioQuarterly','Quick Ratio':'quickRatioQuarterly',
         'Gross Margin':'grossMarginTTM','Operating Margin':'operatingMarginTTM',
         'Profit Margin':'netProfitMarginTTM'}

def missing(value):
    if value is None:return True
    try:
        if pd.isna(value):return True
    except (ValueError,TypeError):pass
    return isinstance(value,str) and value.strip().lower() in {'','nan','na','n/a','none'}

def numeric(value):
    try:
        v=float(value)
        return v if math.isfinite(v) else None
    except (TypeError,ValueError):return None

def rating(record):
    counts=[numeric(record.get(k)) for k in ('strongBuy','buy','hold','sell','strongSell')]
    if any(v is None or v<0 for v in counts) or sum(counts)==0:return None
    return sum((i+1)*v for i,v in enumerate(counts))/sum(counts)

class PriorityFinancials:
    def __init__(self,destination,*,env=None,http=None,clock=None,sleep=None,seconds=900):
        self.env=os.environ if env is None else env
        self.http=http or requests.Session();self.clock=clock or time.monotonic;self.sleep=sleep or time.sleep
        self.deadline=self.clock()+seconds;self.last={};self.stopped=set();self.blocked=set()
        self.keys={'finnhub':self.env.get('FINNHUB_API_KEY') or self.env.get('FINNHUB_API',''),
                   'fmp':self.env.get('SCREENER_FMP_API_KEY') or self.env.get('FMP_API_KEY') or self.env.get('FMP_API',''),
                   'alpha_vantage':self.env.get('ALPHA_VANTAGE') or self.env.get('ALPHAVANTAGE','')}
        self.caps={'finnhub':500,'fmp':35,'alpha_vantage':15}
        self.out=Path(destination);self.out.mkdir(parents=True,exist_ok=True)
        self.usage=NewsApiBudget(self.env.get('SCREENER_PROVIDER_USAGE_PATH','state/news_api_usage.json'))
        self.report={'started_at':datetime.now(timezone.utc).isoformat(),'configured':{p:bool(v) for p,v in self.keys.items()},'requests':[],'fills':[],'pending':[],'candidates':[]}

    def save(self,frame=None):
        p=self.out/'priority_api_report.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(self.report,indent=2,allow_nan=False));tmp.replace(p)
        if frame is not None:
            p=self.out/'priority_checkpoint.csv';tmp=p.with_suffix('.tmp');frame.to_csv(tmp,index=False);tmp.replace(p)

    def get(self,provider,endpoint,params,*,ticker):
        if not self.keys[provider] or provider in self.stopped or (provider,endpoint) in self.blocked:return None
        if sum(r['provider']==provider for r in self.report['requests'])>=self.caps[provider] or self.clock()+12>=self.deadline:return None
        if provider in {'fmp','alpha_vantage'} and not self.usage.reserve(provider,day_limit=250 if provider=='fmp' else 25):return None
        spacing=1.15 if provider=='finnhub' else 13.1 if provider=='alpha_vantage' else .5
        wait=max(0,self.last.get(provider,self.clock()-spacing)+spacing-self.clock())
        if self.clock()+wait+12>=self.deadline:return None
        if wait:self.sleep(wait)
        self.last[provider]=self.clock()
        params=dict(params);headers={'User-Agent':'AI-Screener bounded API fields/1.0'}
        if provider=='finnhub':headers['X-Finnhub-Token']=self.keys[provider]
        else:params['apikey']=self.keys[provider]
        record={'provider':provider,'endpoint':endpoint,'ticker':ticker,'observed_at':datetime.now(timezone.utc).isoformat()};self.report['requests'].append(record)
        try:
            response=self.http.get(endpoint,params=params,headers=headers,timeout=10)
            record.update(http_status=response.status_code,quota_headers={k:v for k,v in response.headers.items() if any(s in k.lower() for s in ['ratelimit','rate-limit','retry-after'])})
            try:payload=response.json()
            except ValueError:payload={'error':str(response.text)[:600]}
            error=payload.get('error') or payload.get('Error Message') or payload.get('Information') or payload.get('Note') if isinstance(payload,dict) else None
            if response.status_code>=400 or error:
                text=str(error or payload)[:1200]
                for secret in self.keys.values():
                    if secret:text=text.replace(secret,'[REDACTED]')
                record.update(status='SOURCE_FAILED',message=text)
                if response.status_code in {401,429} or '25 requests' in text.lower():self.stopped.add(provider)
                elif response.status_code==403 or 'premium' in text.lower() or 'restricted' in text.lower():self.blocked.add((provider,endpoint))
                self.save();return None
            record['status']='OK';record['records']=len(payload) if isinstance(payload,list) else len(payload.get('data',[])) if isinstance(payload,dict) and isinstance(payload.get('data'),list) else 1
            with gzip.open(self.out/f'api_{len(self.report["requests"]):04d}.json.gz','wt') as f:json.dump(payload,f)
            self.save();return payload
        except Exception as exc:
            record.update(status='SOURCE_FAILED',error_type=type(exc).__name__);self.blocked.add((provider,endpoint));self.save();return None

    def put(self,frame,index,field,value,provider,source_field,*,period=None,definition=None):
        if value is None or (isinstance(value,(int,float)) and not math.isfinite(value)):return
        if field not in frame:frame[field]=None
        if not missing(frame.at[index,field]):return
        if isinstance(value,str) and frame[field].dtype.kind not in {'O','U','S'}:frame[field]=frame[field].astype(object)
        frame.at[index,field]=value
        self.report['fills'].append({'ticker':str(frame.at[index,'Ticker']),'field':field,'value':value,'provider':provider,'source_field':source_field,'period':period,'definition':definition,'observed_at':datetime.now(timezone.utc).isoformat()})

    def apply(self,frame,session,current_bars_path=None):
        result=frame.copy();self.save(result)
        if current_bars_path and Path(current_bars_path).exists():
            with gzip.open(current_bars_path,'rt') as f:payload=json.load(f)
            if payload.get('session')==session:
                for index,row in result.iterrows():
                    rec=payload.get('bars',{}).get(str(row.get('Yahoo Ticker') or row['Ticker']),{});bar=rec.get('bar',{})
                    stamp=pd.to_datetime(bar.get('t'),utc=True,errors='coerce')
                    if pd.notna(stamp) and stamp.tz_convert('America/New_York').date().isoformat()==session:
                        n=numeric(bar.get('n'))
                        if n is not None and n>=0 and n.is_integer():self.put(result,index,'Trades',int(n),'Alpaca','daily_bar.n',period=session,definition='eligible trades in provider SIP daily bar; includes provider session rules')
        for position,(index,row) in enumerate(result.iterrows()):
            ticker=str(row.get('Yahoo Ticker') or row['Ticker']);base='https://finnhub.io/api/v1/'
            need=lambda f:missing(result.at[index,f]) if f in result else True
            if self.clock()+12>=self.deadline:
                self.report['pending'].extend(str(x) for x in result.loc[index:,'Ticker']);break
            # Profile establishes identity/currency; financial fills require USD.
            profile=self.get('finnhub',base+'stock/profile2',{'symbol':ticker},ticker=ticker)
            identity=bool(isinstance(profile,dict) and profile.get('ticker')==ticker and profile.get('name'))
            usd=identity and profile.get('currency')=='USD'
            eps_usd=usd and profile.get('estimateCurrency',profile.get('currency'))=='USD'
            if identity:
                self.put(result,index,'Company',profile.get('name'),'Finnhub','profile2.name')
                self.put(result,index,'Company Website',profile.get('weburl'),'Finnhub','profile2.weburl')
                if usd:
                    v=numeric(profile.get('marketCapitalization'));self.put(result,index,'Market Cap',v*1e6 if v is not None and v>0 else None,'Finnhub','profile2.marketCapitalization',definition='USD millions converted to USD')
                    v=numeric(profile.get('shareOutstanding'));self.put(result,index,'Shares Outstanding',v*1e6 if v is not None and v>0 else None,'Finnhub','profile2.shareOutstanding',definition='millions converted to shares')
            if usd and any(need(f) for f in METRICS):
                data=self.get('finnhub',base+'stock/metric',{'symbol':ticker,'metric':'all'},ticker=ticker)
                if isinstance(data,dict) and data.get('symbol')==ticker:
                    m=data.get('metric',{})
                    for field,key in METRICS.items():
                        industry=str(row.get('Industry','')).lower()
                        if field=='EV/EBITDA' and any(x in industry for x in ('bank','insurance')):continue
                        if field=='Operating Margin' and 'bank' in industry:continue
                        v=numeric(m.get(key))
                        if field=='EV/EBITDA' and v is not None and v<=0:continue
                        self.put(result,index,field,v,'Finnhub',key,definition='provider TTM metric' if key.endswith('TTM') else 'provider latest quarterly ratio' if key.endswith('Quarterly') else 'provider beta; lookback not specified')
            if eps_usd and need('EPS Surprise'):
                data=self.get('finnhub',base+'stock/earnings',{'symbol':ticker,'limit':4},ticker=ticker)
                eligible=[x for x in data or [] if isinstance(x,dict) and x.get('symbol')==ticker and str(x.get('period','9999'))<=session and numeric(x.get('actual')) is not None and numeric(x.get('estimate')) is not None] if isinstance(data,list) else []
                if eligible:
                    q=max(eligible,key=lambda x:x['period']);self.put(result,index,'EPS Surprise',numeric(q.get('surprisePercent')),'Finnhub','stock/earnings.surprisePercent',period=q['period'],definition='provider reported EPS surprise percentage; observation time retained')
            if identity and need('Analyst Recom'):
                data=self.get('finnhub',base+'stock/recommendation',{'symbol':ticker},ticker=ticker)
                eligible=[x for x in data or [] if isinstance(x,dict) and x.get('symbol')==ticker and str(x.get('period','9999'))<=session] if isinstance(data,list) else []
                if eligible:
                    q=max(eligible,key=lambda x:x['period']);self.put(result,index,'Analyst Recom',rating(q),'Finnhub','recommendation counts',period=q['period'],definition='count weighted consensus: strongBuy1 buy2 hold3 sell4 strongSell5; provider analyst universe')
            if eps_usd and (need('EPS Next Q') or need('Earnings Date')):
                upper=(pd.Timestamp(session)+pd.Timedelta(days=100)).date().isoformat()
                data=self.get('finnhub',base+'calendar/earnings',{'symbol':ticker,'from':session,'to':upper},ticker=ticker)
                eligible=[x for x in (data or {}).get('earningsCalendar',[]) if x.get('symbol')==ticker and x.get('date','')>session] if isinstance(data,dict) else []
                if eligible:
                    q=min(eligible,key=lambda x:x['date'])
                    self.put(result,index,'Earnings Date',q['date'],'Finnhub','calendar/earnings.date',definition='next scheduled report date')
                    self.put(result,index,'EPS Next Q',numeric(q.get('epsEstimate')),'Finnhub','calendar/earnings.epsEstimate',period=f"FY{q.get('year')} Q{q.get('quarter')}",definition='USD/share consensus for next scheduled quarterly report')
            if need('EPS Surprise') and self.keys['alpha_vantage']:
                data=self.get('alpha_vantage','https://www.alphavantage.co/query',{'function':'EARNINGS','symbol':ticker},ticker=ticker)
                q=[x for x in (data or {}).get('quarterlyEarnings',[]) if x.get('reportedDate','9999')<=session] if isinstance(data,dict) and data.get('symbol')==ticker else []
                if q:
                    x=max(q,key=lambda a:a['reportedDate']);self.put(result,index,'EPS Surprise',numeric(x.get('surprisePercentage')),'Alpha Vantage','EARNINGS.surprisePercentage',period=x.get('fiscalDateEnding'))
            self.save(result)
            print(f'Priority APIs: {position+1}/{len(result)} tickers; {len(self.report["fills"])} accepted gap fills; {len(self.report["requests"])} requests',flush=True)
        # Small FMP samples only for unresolved difficult fields; blocked endpoints stop once.
        for field,endpoint,params in [('EPS Next Q','analyst-estimates',{'period':'quarter','limit':2}),('Analyst Recom','grades-consensus',{}),('Revenue Surprise %','earnings',{'limit':4})]:
            if field not in result:continue
            for index,row in result[result[field].apply(missing)].head(3).iterrows():
                ticker=str(row.get('Yahoo Ticker') or row['Ticker'])
                payload=self.get('fmp','https://financialmodelingprep.com/stable/'+endpoint,dict(params,symbol=ticker),ticker=ticker)
                if payload:
                    # Preserve candidates for review; never confuse annual estimates or current rating labels with exact field definitions.
                    self.report['candidates'].append({'ticker':ticker,'field':field,'provider':'FMP','endpoint':endpoint,'status':'DEFINITION_REVIEW_REQUIRED'})
                self.save(result)
        self.report['ended_at']=datetime.now(timezone.utc).isoformat();self.report['filled_fields']=len(self.report['fills']);self.save(result)
        return result,self.report
