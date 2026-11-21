"""Small, manual TradingView and Finviz bulk prototype. No schedules."""
import argparse, csv, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SETTINGS = json.loads((ROOT / 'reference_settings.json').read_text())
FINVIZ = json.loads((ROOT / 'finviz_fields.json').read_text())
BASE = json.loads((ROOT / 'reference_columns.json').read_text())
# Raw names are retained to avoid asserting false equivalence with Finviz.
TV = ['name','description','exchange','type','country','close','open','high','low','volume',
      'market_cap_basic','float_shares_outstanding_current','total_shares_outstanding_current',
      'average_volume_10d_calc','relative_volume_10d_calc','Perf.W','Perf.1M',
      'beta_5_year','gross_margin','operating_margin','enterprise_value_ebitda_ttm',
      'earnings_per_share_forecast_next_fq','eps_surprise_percent_fq',
      'revenue_surprise_percent_fq','quick_ratio_fq','long_term_debt_to_equity_fq']
URL = 'https://scanner.tradingview.com/america/scan'


def request(url, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    headers = {'User-Agent':'Mozilla/5.0 (compatible; PersonalStockResearch/1.0)', 'Accept':'application/json,text/html'}
    if data is not None: headers['Content-Type'] = 'application/json'
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=15) as r:
        return r.read().decode('utf-8')


def number(x):
    try: return float(x) if x is not None else None
    except (TypeError, ValueError): return None


def group(row):
    x=number(row.get('TV.market_cap_basic'))
    if x is None or x < 0 or x > 10_000_000_000: return 'other'
    if x < 300_000_000: return 'micro'
    if x < 2_000_000_000: return 'small'
    return 'mid'


def eligible(r):
    cap=number(r.get('TV.market_cap_basic')); price=number(r.get('TV.close'))
    avg=number(r.get('TV.average_volume_10d_calc')); rvol=number(r.get('TV.relative_volume_10d_calc'))
    week=number(r.get('TV.Perf.W')); month=number(r.get('TV.Perf.1M'))
    fl=number(r.get('TV.float_shares_outstanding_current'))
    # Provisional: 10-day TradingView average may differ from the prior Finviz profile.
    return (r.get('TV.country') == 'United States' and cap is not None and 100_000_000 <= cap <= 10_000_000_000
            and price is not None and price > 2 and avg is not None and avg > 100_000
            and rvol is not None and rvol >= .7 and week is not None and week > -5
            and month is not None and month > 0 and (fl is None or 7_500_000 <= fl <= 140_000_000))


def save(out, rows, status):
    out.mkdir(parents=True, exist_ok=True)
    columns=list(dict.fromkeys(BASE + ['News Time','News Title','News URL','Daily Digest','Snapshot At','Market Cap Group','Source Status'] + ['TV.'+c for c in TV] + ['Finviz Raw JSON']))
    selected=sorted((x for x in rows if eligible(x)),key=lambda x:(number(x.get('TV.Perf.W')),x['Ticker']))[:500]
    for name, subset in [(g,[r for r in rows if group(r)==g]) for g in ('micro','small','mid','other')]+[('finviz_style',selected)]:
        if name=='other' and not subset: continue
        target=out/(name+'.csv'); tmp=target.with_suffix('.tmp')
        with tmp.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore');w.writeheader()
            for i,row in enumerate(subset,1): w.writerow({k:(i if k=='No.' else row.get(k) if row.get(k) is not None else 'NA') for k in columns})
        tmp.replace(target)
    (out/'status.json').write_text(json.dumps({**status,'rows':len(rows),'selected':len(selected),'selection_warning':'TradingView 10-day average volume is provisional; current fields are a subset, not all provider fields. Yahoo/Alpaca fields are not implemented.'},indent=2)+'\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--sample',type=int,default=50,choices=[20,50,100]);p.add_argument('--output',default='lean_test/output');a=p.parse_args()
    out=Path(a.output)/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');now=datetime.now(timezone.utc).isoformat()
    rows=[];status={'started_at':now,'status':'PARTIAL','errors':[],'requests':{'TradingView':0,'Finviz':0}}
    try:
        payload={'filter':[{'left':'exchange','operation':'in_range','right':['NASDAQ','NYSE']},{'left':'type','operation':'equal','right':'stock'}], 'columns':TV,'range':[0,a.sample], 'sort':{'sortBy':'name','sortOrder':'asc'}}
        status['requests']['TradingView']+=1
        d=json.loads(request(URL,payload));items=d.get('data')
        if not isinstance(items,list) or not items: raise ValueError('TradingView returned no rows')
        status['provider_total']=d.get('totalCount')
        for item in items:
            v=dict(zip(TV,item.get('d',[])))
            if v.get('country')!='United States': continue
            r={'Ticker':v['name'],'Company':v.get('description'),'Snapshot At':now,'Source Status':'TradingView only',**{'TV.'+k:val for k,val in v.items()}}
            r['Market Cap Group']=group(r);rows.append(r)
        save(out,rows,status)
        chosen=[r for r in rows if eligible(r)]
        # Finviz supports comma-separated ticker lists. One page per 20 candidates.
        for start in range(0,len(chosen),20):
            batch=chosen[start:start+20]; params={'v':'152','t':','.join(r['Ticker'] for r in batch),'c':SETTINGS['columns']}
            status['requests']['Finviz']+=1
            try:
                page=request('https://finviz.com/screener/stocks?'+urllib.parse.urlencode(params));parsed=None
                for script in re.findall(r'<script[^>]*type="application/json"[^>]*>(.*?)</script>',page,re.S):
                    x=json.loads(script)
                    if isinstance(x,dict) and 'screenerType' in x: parsed=x['data'];break
                if parsed is None: raise ValueError('Finviz page data unavailable')
                by={r['Ticker']:r for r in batch}
                for item in parsed.get('rows',[]):
                    raw={**item.get('text',{}),**item.get('numbers',{})};row=by.get(raw.get('ticker'))
                    if row is None: continue
                    for src,dst in FINVIZ.items():
                        if raw.get(src) is not None: row[dst]=raw[src]
                    if row.get('Average Volume') is not None: row['Average Volume']/=1000
                    row['News Title']=raw.get('newsTitle');row['News Time']=raw.get('newsTime');row['News URL']=raw.get('newsUrl');row['Daily Digest']=raw.get('wiimDailyDigest')
                    row['Finviz Raw JSON']=json.dumps(raw,separators=(',',':'));row['Source Status']='TradingView and Finviz'
            except (urllib.error.URLError,ValueError,KeyError,TypeError) as e:
                status['errors'].append('Finviz: '+str(e)[:300]);break
            finally: save(out,rows,status)
            time.sleep(.5)
        status['status']='TEST_WITH_GAPS' if status['errors'] else 'TEST_COMPLETE_UNVERIFIED';save(out,rows,status)
    except Exception as e:
        status['errors'].append(type(e).__name__+': '+str(e)[:300]);status['status']='FAILED' if not rows else 'PARTIAL';save(out,rows,status)
    print(json.dumps({'output':str(out),'status':status['status'],'rows':len(rows),'errors':status['errors']}))
    return 0 if rows else 1

if __name__=='__main__': sys.exit(main())
