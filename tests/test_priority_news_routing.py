from datetime import datetime,timezone
from collectors.news_provider_discovery import KeyedNewsDiscovery

class Response:
    status_code=200
    headers={}
    def __init__(self,payload):self.payload=payload
    def json(self):return self.payload
    def raise_for_status(self):pass

def test_lower_quota_sources_skipped_when_batch_covers_every_bucket():
    class Client:
        def __init__(self):self.urls=[]
        def get(self,url,**kw):
            self.urls.append(url)
            assert url.endswith('/news') and 'alpaca' in url
            return Response({'news':[{'headline':'ABC Industries reports update '+str(i),'url':'https://example.com/release/'+str(i),'created_at':date+'T12:00:00Z'} for i,date in enumerate(['2026-10-26','2026-10-18','2026-10-11','2026-10-04'])]})
    c=Client()
    p=KeyedNewsDiscovery([{'Ticker':'ABC','Company':'ABC Industries'}],datetime(2026,10,28,23,59,tzinfo=timezone.utc),c,
        env={'ALPACA_API_KEY':'x','ALPACA_SECRET_KEY':'y','FINNHUB_API':'f','GNEWS_API_KEY':'g','MARKETAUX_API_TOKEN':'m','NEWSDATA_API_KEY':'n'})
    out=p.load()
    assert len(out['items'])==4
    assert len(c.urls)==1
    assert p.report['providers']['finnhub']['status']=='no_remaining_news_gaps'
    assert p.report['providers']['gnews']['requests']==0

def test_finnhub_list_normalized_and_minute_pacing_applied():
    class Client:
        def get(self,url,**kw):return Response([{'headline':'ABC Industries update','url':'https://example.com/release','datetime':1793016000}])
    tick=[0.];waits=[]
    def sleep(n):waits.append(n);tick[0]+=n
    p=KeyedNewsDiscovery([{'Ticker':'ABC','Company':'ABC Industries'}],datetime(2026,10,28,23,59,tzinfo=timezone.utc),Client(),env={'FINNHUB_API':'f'},monotonic=lambda:tick[0],sleep=sleep)
    first=p._request('finnhub','https://finnhub.io/api/v1/company-news')
    second=p._request('finnhub','https://finnhub.io/api/v1/company-news')
    assert len(first['news'])==1 and len(second['news'])==1
    assert waits==[1.15]
