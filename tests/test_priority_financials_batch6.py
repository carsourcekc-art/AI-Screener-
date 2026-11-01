from datetime import datetime,timezone,timedelta
from email.utils import format_datetime
import pandas as pd

from collectors.priority_financials import PriorityFinancials, rating, reported_surprise, strict_date


class Budget:
    outcomes=[]
    def __init__(self, *a, **kw): pass
    def provider_state(self, *a, **kw): return {}
    def claim_interval(self, *a, **kw): return 0
    def record_provider_outcome(self, provider, outcome, **kw): self.outcomes.append((provider,outcome,kw)); return {}
    def reserve(self, *a, **kw): return True


class Response:
    status_code = 200
    headers = {}
    def __init__(self, payload): self.payload = payload
    def json(self): return self.payload


class Http:
    def __init__(self, payloads): self.payloads = payloads; self.calls = []
    def get(self, url, **kwargs):
        self.calls.append(url)
        return Response(self.payloads[url.rsplit('/', 1)[-1]])


def test_recommendation_rejects_stale_and_future_and_preserves_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr('collectors.priority_financials.NewsApiBudget', Budget)
    data = {
        'profile2': {'ticker':'ABC','name':'ABC Inc','currency':'CAD'},
        'recommendation': [
            {'symbol':'ABC','period':'2026-08-01','strongBuy':0,'buy':2,'hold':0,'sell':0,'strongSell':0},
            {'symbol':'ABC','period':'2026-10-29','strongBuy':10,'buy':0,'hold':0,'sell':0,'strongSell':0},
            {'symbol':'ABC','period':'2026-07-01','strongBuy':1,'buy':0,'hold':0,'sell':0,'strongSell':0},
            {'symbol':'ABC','period':'2026-11-01','strongBuy':10,'buy':0,'hold':0,'sell':0,'strongSell':0},
        ],
    }
    http=Http(data)
    collector=PriorityFinancials(tmp_path/'out', env={'FINNHUB_API_KEY':'test'}, http=http)
    out, report=collector.apply(pd.DataFrame([{'Ticker':'ABC','Yahoo Ticker':'ABC'}]), '2026-10-30')
    assert out.at[0,'Analyst Recom'] == 1.0
    assert len(report['rejected_candidates']) == 3
    assert {x['period'] for x in report['rejected_candidates']} == {'2026-08-01','2026-07-01','2026-11-01'}
    assert all(x['period'] == '2026-10-29' for x in report['fills'] if x['field']=='Analyst Recom')


def test_does_not_call_unsupported_or_premium_apis(tmp_path, monkeypatch):
    monkeypatch.setattr('collectors.priority_financials.NewsApiBudget', Budget)
    data={'profile2': {'ticker':'ABC','name':'ABC Inc','currency':'USD'}}
    http=Http(data)
    c=PriorityFinancials(tmp_path/'out',env={'FINNHUB_API_KEY':'test','FMP_API_KEY':'test','ALPHA_VANTAGE':'test'},http=http)
    _,report=c.apply(pd.DataFrame([{'Ticker':'ABC','Yahoo Ticker':'ABC','Revenue Surprise %':None}]),'2026-10-30')
    assert not any('financialmodelingprep' in x for x in http.calls)
    assert 'Revenue Surprise %' in report['unsupported_fields']


def test_alpha_vantage_eps_surprise_uses_saved_successful_route_without_profile(tmp_path, monkeypatch):
    monkeypatch.setattr('collectors.priority_financials.NewsApiBudget', Budget)
    class Alpha:
        def __init__(self): self.calls=[]
        def get(self,url,params,**kwargs):
            self.calls.append((url,dict(params)))
            return Response({'quarterlyEarnings':[{'reportedDate':'2026-10-01','fiscalDateEnding':'2026-09-30','reportedEPS':1.05,'estimatedEPS':1.0,'surprisePercentage':5.0}]})
    row={'Ticker':'ABC','Yahoo Ticker':'ABC','Company':'ABC Inc','Company Website':'https://abc.example','Market Cap':100,'Shares Outstanding':10,'Analyst Recom':2,'EPS Next Q':1.2,'Earnings Date':'2026-11-01'}
    row.update({'EPS (ttm)':1,'EV/EBITDA':8,'Current Ratio':2,'Quick Ratio':1.5,'Gross Margin':50,'Operating Margin':20,'Profit Margin':10})
    http=Alpha()
    c=PriorityFinancials(tmp_path/'out',env={'ALPHAVANTAGE':'test'},http=http)
    out,report=c.apply(pd.DataFrame([row]),'2026-10-30')
    assert out.at[0,'EPS Surprise']==5.0
    assert len(http.calls)==1 and http.calls[0][1]['function']=='EARNINGS'
    assert report['fills'][0]['provider']=='Alpha Vantage'
    assert out.at[0,'EPS Surprise Source']=='Alpha Vantage:EARNINGS.surprisePercentage'
    assert out.at[0,'EPS Surprise Status']=='FILLED_API'
    assert out.at[0,'EPS Surprise Period']=='2026-09-30'
    assert out.at[0,'EPS Surprise Published Date']=='2026-10-01'
    assert out.at[0,'EPS Surprise Retrieved At']


def test_alpha_vantage_uses_persisted_daily_allowance_without_phantom_reservation(tmp_path):
    from collectors.news_api_budget import NewsApiBudget

    class Clock:
        def __init__(self):
            self.value = 0.0
            self.wall = datetime(2026, 10, 30, tzinfo=timezone.utc)
        def monotonic(self): return self.value
        def sleep(self, seconds):
            self.value += seconds
            self.wall += timedelta(seconds=seconds)

    clock = Clock()
    http = Http({'query': {}})
    collector = PriorityFinancials(tmp_path / 'out', env={'ALPHAVANTAGE': 'test',
        'SCREENER_PROVIDER_USAGE_PATH': str(tmp_path / 'usage.json')},
        http=http, clock=clock.monotonic, sleep=clock.sleep, seconds=19,
        session_id='quota-test')
    collector.usage.clock = lambda: clock.wall

    assert collector.caps['alpha_vantage'] == 25
    assert collector.get('alpha_vantage', 'https://www.alphavantage.co/query',
        {'function': 'EARNINGS', 'symbol': 'AAA'}, ticker='AAA') == {}
    assert collector.usage.allowance('alpha_vantage', day_limit=25) == 24

    # The 13.1 second spacing plus the 12 second request reserve cannot fit.
    # This must stop before the durable daily counter is incremented.
    assert collector.get('alpha_vantage', 'https://www.alphavantage.co/query',
        {'function': 'EARNINGS', 'symbol': 'BBB'}, ticker='BBB') is None
    assert len(http.calls) == 1
    assert collector.usage.allowance('alpha_vantage', day_limit=25) == 24


def test_alpha_vantage_rejects_fiscal_period_after_report_date(tmp_path, monkeypatch):
    monkeypatch.setattr('collectors.priority_financials.NewsApiBudget', Budget)
    class Alpha:
        def get(self, *args, **kwargs):
            return Response({'quarterlyEarnings': [{'reportedDate': '2026-10-01',
                'fiscalDateEnding': '2027-03-31', 'reportedEPS': 1.05,
                'estimatedEPS': 1, 'surprisePercentage': 5}]})
    collector = PriorityFinancials(tmp_path, env={'ALPHAVANTAGE': 'test'}, http=Alpha())
    out, report = collector.apply(pd.DataFrame([_filled_row(**{'EPS Surprise': None})]), '2026-10-30')
    assert pd.isna(out.at[0, 'EPS Surprise'])
    assert any(item['field'] == 'EPS Surprise' for item in report['rejected_candidates'])


def _filled_row(**overrides):
    row={'Ticker':'ABC','Yahoo Ticker':'ABC','Company':'ABC Inc','Company Website':'https://abc.example','Market Cap':100,'Shares Outstanding':10,'EPS (ttm)':1,'EV/EBITDA':8,'Current Ratio':2,'Quick Ratio':1.5,'Gross Margin':50,'Operating Margin':20,'Profit Margin':10,'EPS Surprise':5,'EPS Next Q':1.2,'Earnings Date':'2026-11-01','Analyst Recom':2}
    row.update(overrides)
    return row


def test_analyst_rating_requires_integer_counts_and_refuses_conflicting_latest_period(tmp_path, monkeypatch):
    monkeypatch.setattr('collectors.priority_financials.NewsApiBudget',Budget)
    assert rating({'strongBuy':.5,'buy':0,'hold':0,'sell':0,'strongSell':0}) is None
    data={'recommendation':[
        {'symbol':'ABC','period':'2026-10-29','strongBuy':4,'buy':0,'hold':0,'sell':0,'strongSell':0},
        {'symbol':'ABC','period':'2026-10-29','strongBuy':0,'buy':4,'hold':0,'sell':0,'strongSell':0},
    ]}
    http=Http(data);collector=PriorityFinancials(tmp_path/'out',env={'FINNHUB_API_KEY':'test'},http=http)
    out,report=collector.apply(pd.DataFrame([_filled_row(**{'Analyst Recom':None})]),'2026-10-30')
    assert not http.calls or all(url.endswith('/recommendation') for url in http.calls)
    assert pd.isna(out.at[0,'Analyst Recom'])
    assert any('conflicting recommendation records' in r['reason'] for r in report['rejected_candidates'])


def test_finnhub_earnings_route_disabled_after_empty_saved_responses(tmp_path, monkeypatch):
    monkeypatch.setattr('collectors.priority_financials.NewsApiBudget',Budget)
    assert reported_surprise(1.05,1,5)==5
    assert reported_surprise(1.05,1,50) is None
    assert reported_surprise(1,0,0) is None
    assert strict_date('2026-02-30') is None
    assert strict_date('2026-10-29') is not None
    row=_filled_row(**{'EPS Surprise':None})
    http=Http({});collector=PriorityFinancials(tmp_path/'out',env={'FINNHUB_API_KEY':'test'},http=http)
    out,report=collector.apply(pd.DataFrame([row]),'2026-10-30')
    assert pd.isna(out.at[0,'EPS Surprise'])
    assert not any(url.endswith('/stock/earnings') for url in http.calls)
    assert '0 records' in report['disabled_routes']['Finnhub stock/earnings']


def test_usd_market_currency_alone_does_not_fill_absolute_eps_fields(tmp_path, monkeypatch):
    monkeypatch.setattr('collectors.priority_financials.NewsApiBudget',Budget)
    class Metrics(Http):
        def get(self,url,**kwargs):
            self.calls.append(url)
            if url.endswith('profile2'):return Response({'ticker':'ABC','name':'ABC Inc','currency':'USD','country':'GB'})
            if url.endswith('/metric'):return Response({'symbol':'ABC','metric':{'epsTTM':2,'currentRatioQuarterly':3,'quickRatioQuarterly':2}})
            raise AssertionError(url)
    row=_filled_row(**{'EPS (ttm)':None,'EPS Next Q':None,'Current Ratio':None,'Quick Ratio':None})
    http=Metrics({});collector=PriorityFinancials(tmp_path/'out',env={'FINNHUB_API_KEY':'test'},http=http)
    out,report=collector.apply(pd.DataFrame([row]),'2026-10-30')
    assert pd.isna(out.at[0,'EPS (ttm)']) and pd.isna(out.at[0,'EPS Next Q'])
    assert out.at[0,'Current Ratio']==3 and out.at[0,'Quick Ratio']==2
    assert any(x['field']=='EPS (ttm)' for x in report['rejected_candidates'])


def test_explicit_usd_estimate_currency_allows_next_quarter_eps(tmp_path, monkeypatch):
    monkeypatch.setattr('collectors.priority_financials.NewsApiBudget',Budget)
    class Estimate(Http):
        def get(self,url,**kwargs):
            self.calls.append(url)
            if url.endswith('profile2'):return Response({'ticker':'ABC','name':'ABC Inc','currency':'GBP','country':'GB','estimateCurrency':'USD'})
            if url.endswith('calendar/earnings'):return Response({'earningsCalendar':[{'symbol':'ABC','date':'2026-11-05','epsEstimate':1.2,'year':2026,'quarter':3}]})
            raise AssertionError(url)
    row=_filled_row(**{'EPS Next Q':None})
    http=Estimate({});collector=PriorityFinancials(tmp_path/'out',env={'FINNHUB_API_KEY':'test'},http=http)
    out,_=collector.apply(pd.DataFrame([row]),'2026-10-30')
    assert out.at[0,'EPS Next Q']==1.2


def test_provider_retry_after_is_persisted_and_daily_quota_gets_window_cooldown(tmp_path, monkeypatch):
    monkeypatch.setattr('collectors.priority_financials.NewsApiBudget',Budget)
    Budget.outcomes.clear()
    class RateLimited:
        status_code=429
        headers={'Retry-After':'17'}
        def json(self):return {'error':'slow down'}
    class Http429:
        def get(self,*a,**kw):return RateLimited()
    c=PriorityFinancials(tmp_path/'out',env={'FINNHUB_API_KEY':'test'},http=Http429(),session_id='run-1')
    assert c.get('finnhub','https://finnhub.io/api/v1/stock/profile2',{'symbol':'ABC'},ticker='ABC') is None
    _,outcome,args=Budget.outcomes[-1]
    assert outcome=='rate_limited' and args['cooldown_seconds']==17
    assert 'run-1' in args['scope_id'] and 'ABC' in args['scope_id']

    class DailyQuota:
        status_code=429;headers={'Retry-After':'17',
            'X-RateLimit-Reset':str(datetime.now(timezone.utc).timestamp()+25)}
        def json(self):return {'Note':'Daily quota exhausted; 25 requests per day'}
    class HttpDaily:
        def get(self,*a,**kw):return DailyQuota()
    c=PriorityFinancials(tmp_path/'out2',env={'ALPHAVANTAGE':'test'},http=HttpDaily(),session_id='run-2')
    assert c.get('alpha_vantage','https://www.alphavantage.co/query',{'function':'EARNINGS','symbol':'ABC'},ticker='ABC') is None
    _,outcome,args=Budget.outcomes[-1]
    assert outcome=='daily_quota' and args['cooldown_seconds']>25
    assert args['cooldown_seconds']>25
    class DateRetry:
        headers={'Retry-After':format_datetime(datetime.now(timezone.utc)+timedelta(seconds=60),usegmt=True)}
    seconds=PriorityFinancials._retry_after_seconds(DateRetry())
    assert 0<seconds<=60
    class ResetRetry:
        headers={'X-RateLimit-Reset':str(datetime.now(timezone.utc).timestamp()+25)}
    seconds=PriorityFinancials._retry_after_seconds(ResetRetry())
    assert 0<seconds<=25
