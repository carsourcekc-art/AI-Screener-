"""Short, isolated follow-up trials. Never modifies production screeners."""
import collections
import csv
import concurrent.futures
import datetime as dt
import json
import io
import math
import os
from pathlib import Path
import statistics
import time
import urllib.parse
import urllib.request
import probe

probe.OUT = Path('outputs/remaining-source-trials')
ROOT = Path(__file__).parent
END = '2026-09-30T00:00:00Z'
SYMBOLS = ['WTTR', 'CRCT', 'LTRX', 'FEIM', 'SAIC']
MAP = {
    'EPS Next Q': 'earnings_per_share_forecast_next_fq',
    'EPS Growth Quarter Over Quarter': 'earnings_per_share_diluted_yoy_growth_fq',
    'Gross Margin': 'gross_margin', 'Operating Margin': 'operating_margin',
    'EV/EBITDA': 'enterprise_value_ebitda_ttm', 'Beta': 'beta_5_year',
    'Float %': 'float_shares_percent_current',
}


def compare(ticker, field, candidate, reference, source, fetched, variant=None):
    a, b = probe.numeric(candidate), probe.numeric(reference)
    if field in ('EPS Next Q',):
        tolerance = max(.02, abs(b or 0)*.05)
    elif field == 'Beta':
        tolerance = .05
    elif field in ('EV/EBITDA', 'Market Cap', 'Short Ratio'):
        tolerance = max(.005, abs(b or 0)*.05)
    else:
        tolerance = .5
    row = dict(ticker=ticker, field=field, candidate=a, benchmark=b,
               source=source, fetched_at_utc=fetched, source_asof=None,
               benchmark_session='2026-09-29', benchmark_export_timestamp=None,
               tolerance=tolerance, variant=variant, production_approved=False,
               flags=['PENDING_BENCHMARK', 'ASOF_NOT_ALIGNED'])
    if a is None or b is None:
        row['status'] = 'both_missing' if a is None and b is None else 'source_missing' if a is None else 'benchmark_missing'
    else:
        row['difference'] = a-b
        row['status'] = 'close' if abs(a-b) <= tolerance else 'conflicting'
    return row


def tv(benchmark):
    tickers = list(benchmark['rows'])
    cols = ['name','close','currency','is_primary','market_cap_basic',
            'total_shares_outstanding','shares_outstanding','float_shares_outstanding_current',
            'fiscal_period_end_fq','earnings_release_trading_date_fq'] + list(dict.fromkeys(MAP.values()))
    payload = {'symbols': {'tickers': [f'{e}:{t}' for t in tickers for e in ['NASDAQ','NYSE','AMEX']]},
               'filter':[{'left':'is_primary','operation':'equal','right':True}],
               'columns':cols,'range':[0,180]}
    attempts=[]
    for _ in range(4):
        res=probe.request('https://scanner.tradingview.com/america/scan',payload)
        attempts.append(res)
        if res['status']=='retrieved': break
        invalid=next((c for c in cols if f'"{c}"' in res.get('query_error','')),None)
        if res.get('http_status')!=400 or not invalid: break
        cols.remove(invalid)
    probe.save('tv_raw.json',dict(columns=cols,payload=payload,attempts=attempts))
    grouped=collections.defaultdict(list)
    for rec in res.get('data',{}).get('data',[]):
        grouped[rec['s'].split(':',1)[1]].append(dict(zip(cols,rec['d'])))
    values={t:v[0] for t,v in grouped.items() if len(v)==1}
    checks=[]
    for t,base in benchmark['rows'].items():
        v=values.get(t,{})
        for field,col in MAP.items():
            checks.append(compare(t,field,v.get(col),base.get(field),'TradingView',res['retrieved_at']))
        numerator=probe.numeric(v.get('float_shares_outstanding_current'))
        for denom in ['total_shares_outstanding','shares_outstanding']:
            d=probe.numeric(v.get(denom))
            calc=100*numerator/d if numerator is not None and d else None
            row=compare(t,'Float %',calc,base.get('Float %'),'TradingView calculated',res['retrieved_at'],denom)
            row.update(numerator=numerator,denominator=d)
            if calc is not None and calc>100: row['flags'].append('FLOAT_EXCEEDS_DENOMINATOR')
            checks.append(row)
        cap=probe.numeric(v.get('market_cap_basic'))
        checks.append(compare(t,'Market Cap',cap/1e6 if cap else None,base.get('Market Cap'),'TradingView',res['retrieved_at']))
    probe.save('tv_values.json',values)
    probe.save('comparisons.json',checks)
    summary={}
    for key in {(r['field'],r['variant']) for r in checks}:
        rr=[r for r in checks if (r['field'],r['variant'])==key]
        summary[str(key)] = dict(requested=len(rr),source_available=sum(r['candidate'] is not None for r in rr),
                                statuses=dict(collections.Counter(r['status'] for r in rr)))
    return dict(status=res['status'],returned=len(values),fields=summary)


def external():
    # Documented actual dataset, never Mock. Authentication and coverage are tested separately.
    result={}
    url='https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest'
    payload={'limit':10,'compareFilters':[{'fieldName':'symbolCode','compareType':'EQUAL','fieldValue':'LTRX'}]}
    for name, endpoint, body in [('finra_get',url+'?limit=10',None),('finra_symbol',url,payload),
                                ('openfigi','https://api.openfigi.com/v3/mapping',
                                 [{'idType':'TICKER','idValue':t,'exchCode':'US'} for t in SYMBOLS])]:
        r=probe.request(endpoint,body,headers={'Accept':'application/json'})
        probe.save(name+'.json',r)
        result[name]=dict(status=r['status'],http_status=r.get('http_status'),
                          returned=len(r.get('data',[])) if isinstance(r.get('data'),list) else None)
    identity=os.environ.get('EDGAR_IDENTITY') or os.environ.get('SEC_USER_AGENT','')
    if '@' not in identity or 'noreply' in identity.lower():
        result['sec']=dict(status='NEEDS_CONTACT_EMAIL',reason='No real contact identity configured; no repeated anonymous SEC request.')
    else:
        r=probe.request('https://data.sec.gov/submissions/CIK0001114925.json',headers={'User-Agent':identity})
        # Do not save request headers or contact identity.
        probe.save('sec_submissions.json',r)
        result['sec']=dict(status=r['status'],http_status=r.get('http_status'))
    result['ownership_form4_13f']=dict(status='PENDING_SEC_ACCESS',reason='No verified live filings available; no invented ownership values.')
    return result


def finra_csv(benchmark):
    url='https://cdn.finra.org/equity/otcmarket/biweekly/shrt20260915.csv'
    fetched=probe.utc()
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'AI-Screener-source-trial/1.0'})
        with urllib.request.urlopen(req,timeout=10) as resp:
            raw=resp.read(6_000_001)
        if len(raw)>6_000_000: return {'status':'RESPONSE_TOO_LARGE'}
        probe.OUT.mkdir(parents=True,exist_ok=True)
        (probe.OUT/'finra_20260915.csv').write_bytes(raw)
        text=raw.decode('utf-8-sig')
        dialect=csv.Sniffer().sniff(text[:4000],delimiters=',|\t')
        rows=list(csv.DictReader(io.StringIO(text),dialect=dialect))
        headers=list(rows[0]) if rows else []
        target={}
        # Fields from documented FINRA short-interest schema, not inferred numeric columns.
        for r in rows:
            symbol=r.get('symbolCode')
            if symbol in benchmark['rows']: target[symbol]=r
        tv_values=json.loads((probe.OUT/'tv_values.json').read_text())
        checks=[]
        for t,b in benchmark['rows'].items():
            r=target.get(t,{})
            short=probe.numeric(r.get('currentShortPositionQuantity'))
            numerator=probe.numeric(tv_values.get(t,{}).get('float_shares_outstanding_current'))
            value=100*short/numerator if short is not None and numerator else None
            for field, candidate in [('Short Float',value),('Short Ratio',r.get('daysToCoverQuantity'))]:
                row=compare(t,field,candidate,b.get(field),'FINRA September 15 file + TradingView float' if field=='Short Float' else 'FINRA September 15 file',fetched)
                row.update(source_url=url,source_asof=r.get('settlementDate'),
                           short_interest_shares=short,volume_denominator=r.get('averageDailyVolumeQuantity'),
                           market_class=r.get('marketClassCode'))
                checks.append(row)
        probe.save('finra_comparisons.json',checks)
        probe.save('finra_target_rows.json',target)
        return dict(status='RETRIEVED',total_rows=len(rows),requested=60,matched_tickers=len(target),
                    csv_headers=headers,market_classes=dict(collections.Counter(r.get('marketClassCode') for r in rows)),
                    fields={f:dict(collections.Counter(r['status'] for r in checks if r['field']==f)) for f in ['Short Float','Short Ratio']})
    except Exception as e:
        return dict(status='FAILED',error_type=type(e).__name__)


def slope(pairs):
    if len(pairs)<24: return None
    xs,ys=zip(*pairs)
    mx,my=statistics.mean(xs),statistics.mean(ys)
    denom=sum((x-mx)**2 for x in xs)
    return sum((x-mx)*(y-my) for x,y in pairs)/denom if denom else None


def short_ratio(benchmark):
    key,secret=os.environ.get('ALPACA_API_KEY'),os.environ.get('ALPACA_SECRET_KEY')
    if not key or not secret: return {'status':'MISSING_CONFIGURED_KEYS'}
    path=probe.OUT/'finra_target_rows.json'
    if not path.exists(): return {'status':'FINRA_FILE_UNAVAILABLE'}
    holdings=json.loads(path.read_text())
    bars=collections.defaultdict(list)
    params=dict(symbols=','.join(benchmark['rows']),timeframe='1Day',start='2026-05-01T00:00:00Z',
                end=END,feed='sip',adjustment='split',limit=10000,sort='asc')
    headers={'APCA-API-KEY-ID':key,'APCA-API-SECRET-KEY':secret}
    responses=[]; complete=False
    for _ in range(3):
        r=probe.request('https://data.alpaca.markets/v2/stocks/bars?'+urllib.parse.urlencode(params),headers=headers)
        responses.append(r)
        if r['status']!='retrieved': break
        for t,bb in r['data'].get('bars',{}).items(): bars[t].extend(bb)
        token=r['data'].get('next_page_token')
        if not token: complete=True;break
        params['page_token']=token
    probe.save('short_ratio_bars_raw.json',responses)
    checks=[]
    for t,b in benchmark['rows'].items():
        series=sorted(bars[t],key=lambda x:x['t'])[-63:]
        short=probe.numeric(holdings.get(t,{}).get('currentShortPositionQuantity'))
        adv=statistics.mean(x['v'] for x in series) if len(series)==63 and complete else None
        val=short/adv if short is not None and adv else None
        row=compare(t,'Short Ratio',val,b.get('Short Ratio'),'FINRA + Alpaca SIP 63 session volume',probe.utc(),'63_sessions')
        row.update(short_interest_shares=short,source_asof='2026-09-15',volume_denominator=adv,
                   volume_session_count=len(series),volume_start=series[0]['t'] if series else None,
                   volume_end=series[-1]['t'] if series else None,pagination_complete=complete)
        checks.append(row)
    probe.save('short_ratio_recalculated.json',checks)
    return dict(status='COMPLETED',requested=60,statuses=dict(collections.Counter(r['status'] for r in checks)),
                median_absolute_difference=statistics.median(abs(r['difference']) for r in checks if 'difference' in r))


def monthly_returns(bars):
    last={}
    for b in sorted(bars,key=lambda b:b['t']):
        month=b['t'][:7]
        if month<'2026-09': last[month]=b['c']
    keys=sorted(last)
    return {keys[i]:last[keys[i]]/last[keys[i-1]]-1 for i in range(1,len(keys))
            if (int(keys[i][:4])*12+int(keys[i][5:]))-(int(keys[i-1][:4])*12+int(keys[i-1][5:]))==1}


def alpaca(benchmark):
    key,secret=os.environ.get('ALPACA_API_KEY'),os.environ.get('ALPACA_SECRET_KEY')
    if not key or not secret: return {'status':'MISSING_CONFIGURED_KEYS'}
    headers={'APCA-API-KEY-ID':key,'APCA-API-SECRET-KEY':secret}
    output={}
    # 61 full month endpoints yield 60 monthly return pairs. Sep 2026 is incomplete at benchmark.
    for adjustment in ['split','all']:
        bars=collections.defaultdict(list)
        params=dict(symbols=','.join(SYMBOLS+['SPY']),timeframe='1Day',start='2021-08-01T00:00:00Z',
                    end=END,feed='sip',adjustment=adjustment,limit=10000,sort='asc')
        responses=[]
        complete=False
        for _ in range(3):
            r=probe.request('https://data.alpaca.markets/v2/stocks/bars?'+urllib.parse.urlencode(params),headers=headers)
            responses.append(r)
            if r['status']!='retrieved': break
            for t,bb in r['data'].get('bars',{}).items(): bars[t].extend(bb)
            token=r['data'].get('next_page_token')
            if not token: complete=True; break
            params['page_token']=token
        probe.save('beta_raw_'+adjustment+'.json',responses)
        ref=monthly_returns(bars['SPY'])
        rows=[]
        for t in SYMBOLS:
            own=monthly_returns(bars[t]); months=sorted(own.keys()&ref.keys())[-60:]
            val=slope([(ref[m],own[m]) for m in months]) if complete else None
            row=compare(t,'Beta',val,benchmark['rows'][t].get('Beta'),'Alpaca SIP monthly SPY',probe.utc(),adjustment)
            row.update(observations=len(months),start_month=months[0] if months else None,
                       end_month=months[-1] if months else None,pagination_complete=complete)
            if len(months)<60: row['flags'].append('LESS_THAN_60_MONTHS')
            rows.append(row)
        probe.save('beta_'+adjustment+'.json',rows)
        output['beta_'+adjustment]=rows
    news_symbols=list(benchmark['rows'])[:20]
    params=dict(symbols=','.join(news_symbols),start='2026-09-28T23:31:58Z',end='2026-09-29T23:31:58Z',
                limit=50,sort='desc',include_content='false',exclude_contentless='false')
    r=probe.request('https://data.alpaca.markets/v1beta1/news?'+urllib.parse.urlencode(params),headers=headers)
    probe.save('news_raw.json',r)
    articles={}
    for a in r.get('data',{}).get('news',[]):
        if a.get('url') and a.get('created_at'): articles.setdefault(a['url'],a)
    rows=[]
    for t in news_symbols:
        items=[dict(title=a.get('headline'),url=a['url'],published_at=a['created_at'],summary=a.get('summary'),
                    provider=a.get('source'),symbols=a.get('symbols')) for a in articles.values() if t in a.get('symbols',[])]
        rows.append(dict(ticker=t,articles=items,status='RETRIEVED_NEEDS_RELEVANCE_REVIEW' if items else 'NO_NEWS_RETRIEVED',
                         fetched_at_utc=r['retrieved_at'],window_start=params['start'],window_end=params['end']))
    probe.save('news_ticker_records.json',rows)
    output['news']=dict(status=r['status'],tickers_requested=20,tickers_with_items=sum(bool(x['articles']) for x in rows),
                        distinct_articles=len(articles),pagination_complete=not r.get('data',{}).get('next_page_token'))
    return output


def main():
    started=time.monotonic()
    benchmark=json.loads((ROOT/'remaining_benchmark.json').read_text())
    probe.save('benchmark.json',benchmark)
    report={'production_changed':False,'retrieved_at':probe.utc()}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures={name:pool.submit(fn,benchmark) if name!='external' else pool.submit(fn)
                 for name,fn in [('tradingview',tv),('external',external),('alpaca',alpaca)]}
        for name,f in futures.items():
            try: report[name]=f.result()
            except Exception as e: report[name]={'status':'FAILED','error_type':type(e).__name__}
    report['finra_file']=finra_csv(benchmark)
    report['short_ratio_recalculated']=short_ratio(benchmark)
    report['elapsed_seconds']=round(time.monotonic()-started,3)
    probe.save('report.json',report)
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
