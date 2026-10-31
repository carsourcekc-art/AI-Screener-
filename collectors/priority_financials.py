"""Fill only gaps with paced, measured APIs. No model calls or inferred data."""
from datetime import datetime,timezone,timedelta
from email.utils import parsedate_to_datetime
import re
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
    if isinstance(value,bool):return None
    try:
        v=float(value)
        return v if math.isfinite(v) else None
    except (TypeError,ValueError):return None

def rating(record):
    counts=[numeric(record.get(k)) for k in ('strongBuy','buy','hold','sell','strongSell')]
    if any(v is None or v<0 or not v.is_integer() for v in counts) or sum(counts)==0:return None
    return sum((i+1)*v for i,v in enumerate(counts))/sum(counts)

def strict_date(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):return None
    try:return datetime.strptime(value,'%Y-%m-%d').date()
    except ValueError:return None

def reported_surprise(actual,estimate,provided):
    actual,estimate,provided=map(numeric,(actual,estimate,provided))
    if actual is None or estimate is None or provided is None or estimate==0:return None
    calculated=(actual-estimate)/abs(estimate)*100
    if not math.isfinite(calculated) or not math.isclose(calculated,provided,rel_tol=0.02,abs_tol=0.25):return None
    return round(calculated,6)

class PriorityFinancials:
    def __init__(self,destination,*,env=None,http=None,clock=None,sleep=None,seconds=900,session_id=None):
        self.env=os.environ if env is None else env
        self.http=http or requests.Session();self.clock=clock or time.monotonic;self.sleep=sleep or time.sleep
        self.deadline=self.clock()+seconds;self.last={};self.stopped=set();self.blocked=set()
        self.response_cache={}
        self.keys={'finnhub':self.env.get('FINNHUB_API_KEY') or self.env.get('FINNHUB_API',''),
                   'fmp':self.env.get('SCREENER_FMP_API_KEY') or self.env.get('FMP_API_KEY') or self.env.get('FMP_API',''),
                   'alpha_vantage':self.env.get('ALPHA_VANTAGE') or self.env.get('ALPHAVANTAGE','')}
        self.caps={'finnhub':500,'fmp':35,'alpha_vantage':15}
        self.out=Path(destination);self.out.mkdir(parents=True,exist_ok=True)
        self.usage=NewsApiBudget(self.env.get('SCREENER_PROVIDER_USAGE_PATH','state/news_api_usage.json'))
        self.session_id=session_id
        self.report={'started_at':datetime.now(timezone.utc).isoformat(),'configured':{p:bool(v) for p,v in self.keys.items()},'requests':[],'fills':[],'pending':[],'candidates':[],'rejected_candidates':[],'disabled_routes':{'Finnhub stock/earnings':'Disabled: saved receipt has 8 HTTP 200 responses and 0 records. It cannot fill EPS Surprise and would waste one request per ticker. Use the saved-success Alpha Vantage EARNINGS route, which has reportedDate and 5 observed fills.'},'unsupported':{'Revenue Surprise %':'No saved receipt proves a free endpoint returning actual and consensus revenue for the same fiscal period, currency and units; EPS surprise and revenue growth are not substitutes.','Insider Transactions':'The preserved successful-route evidence does not establish entitlement and semantics for a transactions endpoint.','Institutional Transactions':'Holdings/ownership data is not transaction flow; no proven free transaction endpoint/receipt is available.'}}

    def _scope(self,endpoint,ticker):
        route=endpoint.split('/api/v1/')[-1].replace('/','_')
        run='unscoped' if self.session_id is None else str(self.session_id)
        return f'financials:{run}:{route}:{ticker}'

    @staticmethod
    def _retry_after_seconds(response):
        headers={str(k).lower():v for k,v in getattr(response,'headers',{}).items()}
        value=headers.get('retry-after')
        if value is None:return 0
        try:return max(0.0,float(value))
        except (TypeError,ValueError):
            try:
                when=parsedate_to_datetime(str(value))
                if when.tzinfo is None:when=when.replace(tzinfo=timezone.utc)
                return max(0.0,(when.astimezone(timezone.utc)-datetime.now(timezone.utc)).total_seconds())
            except (TypeError,ValueError,OverflowError):return 0

    def _mark_field(self,frame,index,field,provider,source_field,period,definition,*,published_date=None):
        now=datetime.now(timezone.utc).isoformat()
        metadata={f'{field} Source':f'{provider}:{source_field}',f'{field} Status':'FILLED_API',f'{field} Period':period or '',f'{field} Retrieved At':now,f'{field} Definition':definition or ''}
        if published_date is not None:metadata[f'{field} Published Date']=published_date
        for key,value in metadata.items():
            if key not in frame:frame[key]=None
            if isinstance(value,str) and frame[key].dtype.kind not in {'O','U','S'}:frame[key]=frame[key].astype(object)
            frame.at[index,key]=value

    def save(self,frame=None):
        p=self.out/'priority_api_report.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(self.report,indent=2,allow_nan=False));tmp.replace(p)
        if frame is not None:
            p=self.out/'priority_checkpoint.csv';tmp=p.with_suffix('.tmp');frame.to_csv(tmp,index=False);tmp.replace(p)

    def get(self,provider,endpoint,params,*,ticker):
        cache_key=(provider,endpoint,tuple(sorted((str(k),str(v)) for k,v in params.items())))
        if cache_key in self.response_cache:return self.response_cache[cache_key]
        if not self.keys[provider] or provider in self.stopped or (provider,endpoint) in self.blocked:return None
        if provider == 'fmp': return None
        scope=self._scope(endpoint,ticker)
        state=self.usage.provider_state(provider,scope_id=scope,run_scope_id=self.session_id)
        if state.get('disabled') or state.get('run_disabled') or state.get('cooldown_active'):return None
        if sum(r['provider']==provider for r in self.report['requests'])>=self.caps[provider] or self.clock()+12>=self.deadline:return None
        if provider=='alpha_vantage' and not self.usage.reserve('alpha_vantage',day_limit=25):return None
        if provider == 'fmp':return None
        spacing=1.15 if provider=='finnhub' else 13.1 if provider=='alpha_vantage' else .5
        wait=max(0,self.last.get(provider,self.clock()-spacing)+spacing-self.clock())
        if provider=='finnhub':wait=max(wait,self.usage.claim_interval('finnhub',min_interval_seconds=1.25))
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
                outcome='rate_limited' if response.status_code==429 or 'rate limit' in text.lower() else 'premium_endpoint' if response.status_code==403 or 'premium' in text.lower() or 'restricted' in text.lower() else 'invalid_key' if response.status_code==401 else 'daily_quota' if 'quota' in text.lower() or 'daily' in text.lower() or '25 requests' in text.lower() else 'transient'
                cooldown=self._retry_after_seconds(response)
                if outcome=='rate_limited' and cooldown<=0:cooldown=60
                if outcome=='daily_quota' and cooldown<=0:
                    now=datetime.now(timezone.utc);cooldown=(now.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)-now).total_seconds()
                if outcome=='daily_quota':self.stopped.add(provider)
                self.usage.record_provider_outcome(provider,outcome,cooldown_seconds=cooldown,scope_id=scope,run_scope_id=self.session_id)
                self.save();return None
            record['status']='OK';record['records']=len(payload) if isinstance(payload,list) else len(payload.get('data',[])) if isinstance(payload,dict) and isinstance(payload.get('data'),list) else 1
            self.usage.record_provider_outcome(provider,'success',scope_id=scope,run_scope_id=self.session_id)
            with gzip.open(self.out/f'api_{len(self.report["requests"]):04d}.json.gz','wt') as f:json.dump(payload,f)
            self.response_cache[cache_key]=payload
            self.save();return payload
        except Exception as exc:
            record.update(status='SOURCE_FAILED',error_type=type(exc).__name__);self.usage.record_provider_outcome(provider,'transient',scope_id=scope,run_scope_id=self.session_id);self.save();return None

    def put(self,frame,index,field,value,provider,source_field,*,period=None,definition=None,published_date=None):
        if value is None or (isinstance(value,(int,float)) and not math.isfinite(value)):return
        if field not in frame:frame[field]=None
        if not missing(frame.at[index,field]):return
        if isinstance(value,str) and frame[field].dtype.kind not in {'O','U','S'}:frame[field]=frame[field].astype(object)
        frame.at[index,field]=value
        self._mark_field(frame,index,field,provider,source_field,period,definition,published_date=published_date)
        self.report['fills'].append({'ticker':str(frame.at[index,'Ticker']),'field':field,'value':value,'provider':provider,'source_field':source_field,'period':period,'published_date':published_date,'definition':definition,'observed_at':datetime.now(timezone.utc).isoformat()})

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
            ticker=str(row['Ticker'] if missing(row.get('Yahoo Ticker')) else row['Yahoo Ticker']);base='https://finnhub.io/api/v1/'
            need=lambda f:missing(result.at[index,f]) if f in result else True
            if self.clock()+12>=self.deadline:
                self.report['pending'].extend(str(x) for x in result.loc[index:,'Ticker']);break
            # Profile establishes identity/currency; financial fills require USD.
            profile_fields={'Company','Company Website','Market Cap','Shares Outstanding',*METRICS,'EPS Next Q','Earnings Date'}
            wants_profile=any(need(field) for field in profile_fields)
            profile=self.get('finnhub',base+'stock/profile2',{'symbol':ticker},ticker=ticker) if wants_profile else None
            identity=bool(isinstance(profile,dict) and profile.get('ticker')==ticker and profile.get('name'))
            trading_usd=identity and str(profile.get('currency','')).upper()=='USD'
            us_domestic=identity and str(profile.get('country','')).upper() in {'US','USA','UNITED STATES'}
            financials_usd=us_domestic and trading_usd
            estimate_usd=identity and (str(profile.get('estimateCurrency','')).upper()=='USD' or financials_usd)
            if identity:
                self.put(result,index,'Company',profile.get('name'),'Finnhub','profile2.name')
                self.put(result,index,'Company Website',profile.get('weburl'),'Finnhub','profile2.weburl')
                if trading_usd:
                    v=numeric(profile.get('marketCapitalization'));self.put(result,index,'Market Cap',v*1e6 if v is not None and v>0 else None,'Finnhub','profile2.marketCapitalization',definition='USD millions converted to USD')
                v=numeric(profile.get('shareOutstanding'));self.put(result,index,'Shares Outstanding',v*1e6 if v is not None and v>0 else None,'Finnhub','profile2.shareOutstanding',definition='millions converted to shares')
            if identity and any(need(f) for f in METRICS):
                data=self.get('finnhub',base+'stock/metric',{'symbol':ticker,'metric':'all'},ticker=ticker)
                if isinstance(data,dict) and data.get('symbol')==ticker:
                    m=data.get('metric',{})
                    for field,key in METRICS.items():
                        industry=str(row.get('Industry','')).lower()
                        if field=='EV/EBITDA' and any(x in industry for x in ('bank','insurance')):continue
                        if field=='Operating Margin' and 'bank' in industry:continue
                        v=numeric(m.get(key))
                        if field=='EPS (ttm)' and not financials_usd:
                            if v is not None:self.report['rejected_candidates'].append({'ticker':ticker,'field':field,'provider':'Finnhub','endpoint':'stock/metric','source_field':key,'reason':'profile does not prove a US domestic USD financial statement'})
                            continue
                        if field=='EV/EBITDA' and v is not None and v<=0:continue
                        self.put(result,index,field,v,'Finnhub',key,definition='provider TTM metric' if key.endswith('TTM') else 'provider latest quarterly ratio' if key.endswith('Quarterly') else 'provider beta; lookback not specified')
            if need('Analyst Recom'):
                data=self.get('finnhub',base+'stock/recommendation',{'symbol':ticker},ticker=ticker)
                eligible=[]
                if isinstance(data,list):
                    session_date=strict_date(session);cutoff=session_date-pd.Timedelta(days=62) if session_date else None
                    for x in data:
                        if not isinstance(x,dict) or x.get('symbol')!=ticker: continue
                        period=strict_date(x.get('period'))
                        if period is None or session_date is None or period>session_date:
                            self.report['rejected_candidates'].append({'ticker':ticker,'field':'Analyst Recom','provider':'Finnhub','endpoint':'stock/recommendation','period':x.get('period'),'reason':'invalid or future rating period'})
                        elif period<cutoff:
                            self.report['rejected_candidates'].append({'ticker':ticker,'field':'Analyst Recom','provider':'Finnhub','endpoint':'stock/recommendation','period':x.get('period'),'reason':'rating older than 62 days'})
                        elif rating(x) is None:
                            self.report['rejected_candidates'].append({'ticker':ticker,'field':'Analyst Recom','provider':'Finnhub','endpoint':'stock/recommendation','period':x.get('period'),'reason':'rating counts must be nonnegative integers with positive total'})
                        else: eligible.append(x)
                if eligible:
                    newest=max(strict_date(x['period']) for x in eligible);latest=[x for x in eligible if strict_date(x['period'])==newest]
                    counts={tuple(int(numeric(x[k])) for k in ('strongBuy','buy','hold','sell','strongSell')) for x in latest}
                    if len(counts)>1:
                        self.report['rejected_candidates'].append({'ticker':ticker,'field':'Analyst Recom','provider':'Finnhub','endpoint':'stock/recommendation','period':newest.isoformat(),'reason':'conflicting recommendation records for latest period'})
                    else:
                        q=latest[0];self.put(result,index,'Analyst Recom',rating(q),'Finnhub','recommendation counts',period=newest.isoformat(),definition='count weighted consensus: strongBuy1 buy2 hold3 sell4 strongSell5; provider analyst universe')
            if identity and (need('Earnings Date') or (estimate_usd and need('EPS Next Q'))):
                upper=(pd.Timestamp(session)+pd.Timedelta(days=100)).date().isoformat()
                data=self.get('finnhub',base+'calendar/earnings',{'symbol':ticker,'from':session,'to':upper},ticker=ticker)
                session_date=strict_date(session);eligible=[]
                if isinstance(data,dict) and session_date:
                    for x in (data or {}).get('earningsCalendar',[]):
                        if not isinstance(x,dict) or x.get('symbol')!=ticker:continue
                        report_date=strict_date(x.get('date'))
                        if report_date is None or report_date<=session_date:
                            self.report['rejected_candidates'].append({'ticker':ticker,'field':'Earnings Date','provider':'Finnhub','endpoint':'calendar/earnings','period':x.get('date'),'reason':'invalid or non-future scheduled report date'})
                        else:eligible.append((report_date,x))
                if eligible:
                    report_date,q=min(eligible,key=lambda z:z[0])
                    self.put(result,index,'Earnings Date',report_date.isoformat(),'Finnhub','calendar/earnings.date',period=f"FY{q.get('year')} Q{q.get('quarter')}",definition='next scheduled report date')
                    if estimate_usd:self.put(result,index,'EPS Next Q',numeric(q.get('epsEstimate')),'Finnhub','calendar/earnings.epsEstimate',period=f"FY{q.get('year')} Q{q.get('quarter')}",definition='USD/share consensus for next scheduled quarterly report')
                    elif need('EPS Next Q') and numeric(q.get('epsEstimate')) is not None:self.report['rejected_candidates'].append({'ticker':ticker,'field':'EPS Next Q','provider':'Finnhub','endpoint':'calendar/earnings','period':f"FY{q.get('year')} Q{q.get('quarter')}",'reason':'estimate currency not explicitly USD and profile is not proven US domestic'})
            if need('EPS Surprise') and self.keys['alpha_vantage']:
                data=self.get('alpha_vantage','https://www.alphavantage.co/query',{'function':'EARNINGS','symbol':ticker},ticker=ticker)
                session_date=strict_date(session);q=[]
                if isinstance(data,dict) and session_date:
                    for x in (data or {}).get('quarterlyEarnings',[]):
                        if not isinstance(x,dict):continue
                        reported=strict_date(x.get('reportedDate'));period=strict_date(x.get('fiscalDateEnding'))
                        if reported is None or period is None or period>reported or reported>session_date:
                            self.report['rejected_candidates'].append({'ticker':ticker,'field':'EPS Surprise','provider':'Alpha Vantage','endpoint':'EARNINGS','period':x.get('fiscalDateEnding'),'reported_date':x.get('reportedDate'),'reason':'invalid fiscal/reported date or report after screener cutoff'})
                            continue
                        value=reported_surprise(x.get('reportedEPS'),x.get('estimatedEPS'),x.get('surprisePercentage'))
                        if value is None:
                            self.report['rejected_candidates'].append({'ticker':ticker,'field':'EPS Surprise','provider':'Alpha Vantage','endpoint':'EARNINGS','period':x.get('fiscalDateEnding'),'reported_date':x.get('reportedDate'),'reason':'actual, estimate and reported surprise are missing, zero-denominator, or inconsistent'})
                            continue
                        q.append((reported,period,value,x))
                if q:
                    reported,period,value,x=max(q,key=lambda z:z[0]);self.put(result,index,'EPS Surprise',value,'Alpha Vantage','EARNINGS.surprisePercentage',period=period.isoformat(),definition='(reported EPS - consensus EPS) / absolute consensus EPS × 100; matching reported and estimate values',published_date=reported.isoformat())
            self.save(result)
            print(f'Priority APIs: {position+1}/{len(result)} tickers; {len(self.report["fills"])} accepted gap fills; {len(self.report["requests"])} requests',flush=True)
        # Finviz is a last-resort page-scrape backup. Query only tickers with
        # compatible missing fields. Form 4 rows are intentionally not mapped
        # to the screener's exact ownership-change transaction measures.
        from .finviz_backup import fetch_finviz_fields
        self.report['finviz']={'attempted':0,'filled':[],'errors':[]}
        finviz_columns=('Shares Float','Insider Ownership','Institutional Ownership','Short Float','Short Ratio')
        for index,row in result.iterrows():
            wanted=[field for field in finviz_columns if field in result and missing(row.get(field))]
            if not wanted:
                continue
            if self.clock()+12>=self.deadline:
                self.report['finviz']['errors'].append({'ticker':str(row['Ticker']),'status':'BUDGET_EXHAUSTED'})
                break
            raw_symbol=row.get('Yahoo Ticker')
            symbol=str(row['Ticker'] if missing(raw_symbol) else raw_symbol)
            values,status=fetch_finviz_fields(symbol)
            self.report['finviz']['attempted']+=1
            now=datetime.now(timezone.utc).isoformat()
            for field in wanted:
                value=values.get(field)
                if value is None or not missing(result.at[index,field]):
                    continue
                self.put(result,index,field,value,'Finviz (finvizfinance scraper)',field,
                         definition='Finviz quote snapshot; values mapped only when units match; source page not independently audited')
                for suffix,meta in [('Retrieved At',now),('Status',status)]:
                    name=f'{field} {suffix}'
                    if name not in result:result[name]=None
                    result.at[index,name]=meta
                self.report['finviz']['filled'].append({'ticker':symbol,'field':field,'value':value})
            if status!='OK':
                self.report['finviz']['errors'].append({'ticker':symbol,'status':status})
            self.save(result)
        self.report['unsupported_fields']={k:v for k,v in self.report['unsupported'].items() if k in result.columns and result[k].apply(missing).any()}
        self.report['ended_at']=datetime.now(timezone.utc).isoformat();self.report['filled_fields']=len(self.report['fills']);self.save(result)
        return result,self.report
