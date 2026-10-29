import json
from pathlib import Path
import pandas as pd
from collectors.priority_financials import PriorityFinancials,rating

class Response:
    status_code=200
    headers={}
    def __init__(self,payload):self.payload=payload
    def json(self):return self.payload

class Http:
    def __init__(self):self.calls=[]
    def get(self,url,params,headers,timeout):
        self.calls.append(url)
        if url.endswith('profile2'):return Response({'ticker':'ABC','name':'ABC Inc','currency':'USD','estimateCurrency':'USD','marketCapitalization':12,'shareOutstanding':4})
        if url.endswith('/metric'):return Response({'symbol':'ABC','metric':{'epsTTM':2,'currentRatioQuarterly':3,'quickRatioQuarterly':2,'grossMarginTTM':60,'operatingMarginTTM':20,'netProfitMarginTTM':10,'evEbitdaTTM':8}})
        if url.endswith('/earnings') and 'calendar' not in url:return Response([{'symbol':'ABC','period':'2026-06-30','actual':1.1,'estimate':1,'surprisePercent':10},{'symbol':'ABC','period':'2027-06-30','actual':8,'estimate':1,'surprisePercent':700}])
        if url.endswith('/recommendation'):return Response([{'symbol':'ABC','period':'2026-10-01','strongBuy':1,'buy':1,'hold':0,'sell':0,'strongSell':0}])
        if 'calendar' in url:return Response({'earningsCalendar':[{'symbol':'ABC','date':'2026-11-05','epsEstimate':1.2,'year':2026,'quarter':3}]})
        raise AssertionError(url)

def agent(tmp_path,http=None):
    tick=[0.]
    def sleep(n):tick[0]+=n
    return PriorityFinancials(tmp_path/'out',env={'FINNHUB_API_KEY':'sensitive-test-key','SCREENER_PROVIDER_USAGE_PATH':str(tmp_path/'usage.json')},http=http or Http(),clock=lambda:tick[0],sleep=sleep)

def test_preserves_values_converts_units_and_selects_next_report(tmp_path):
    a=agent(tmp_path)
    frame=pd.DataFrame([{'Ticker':'ABC','Yahoo Ticker':'ABC','Market Cap':99.,'EPS (ttm)':9.}])
    out,report=a.apply(frame,'2026-10-28')
    assert out.at[0,'Market Cap']==99 and out.at[0,'EPS (ttm)']==9
    assert out.at[0,'Shares Outstanding']==4000000
    assert out.at[0,'EPS Surprise']==10 and out.at[0,'EPS Next Q']==1.2
    assert out.at[0,'Earnings Date']=='2026-11-05'
    assert out.at[0,'Analyst Recom']==1.5
    assert all('sensitive-test-key' not in p.read_text() for p in (tmp_path/'out').glob('*.json'))

def test_identity_mismatch_never_imports_other_company(tmp_path):
    class Wrong(Http):
        def get(self,*args,**kw):return Response({'ticker':'OTHER','name':'Other','currency':'USD'})
    out,r=agent(tmp_path,Wrong()).apply(pd.DataFrame([{'Ticker':'ABC'}]),'2026-10-28')
    assert not r['fills']

def test_no_credentials_makes_no_requests(tmp_path):
    a=PriorityFinancials(tmp_path/'out',env={'SCREENER_PROVIDER_USAGE_PATH':str(tmp_path/'usage.json')},http=Http())
    _,r=a.apply(pd.DataFrame([{'Ticker':'ABC'}]),'2026-10-28')
    assert not r['requests']

def test_blocked_endpoint_stops_and_redacts_plain_error(tmp_path):
    class Denied(Http):
        def get(self,*args,**kw):
            r=Response(None);r.status_code=403;r.text='Premium endpoint sensitive-test-key'
            def invalid():raise ValueError('non JSON')
            r.json=invalid
            return r
    a=agent(tmp_path,Denied())
    url='https://finnhub.io/api/v1/stock/profile2'
    assert a.get('finnhub',url,{},ticker='ABC') is None
    assert a.get('finnhub',url,{},ticker='XYZ') is None
    assert len(a.report['requests'])==1
    assert a.report['requests'][0]['message']=='Premium endpoint [REDACTED]'

def test_rating_rejects_incomplete_or_negative_counts():
    assert rating({'strongBuy':1}) is None
    assert rating(dict(strongBuy=0,buy=0,hold=0,sell=0,strongSell=0)) is None

def test_non_usd_estimates_not_imported(tmp_path):
    class Cad(Http):
        def get(self,url,**kw):
            r=super().get(url,**kw)
            if url.endswith('profile2'):r.payload['estimateCurrency']='CAD'
            return r
    out,r=agent(tmp_path,Cad()).apply(pd.DataFrame([{'Ticker':'ABC'}]),'2026-10-28')
    assert not any(x['field'] in {'EPS Next Q','EPS Surprise'} for x in r['fills'])
