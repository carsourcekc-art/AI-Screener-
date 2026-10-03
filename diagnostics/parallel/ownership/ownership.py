"""Bounded ownership candidate trial. Never writes production output."""
import csv, gzip, json, os, re, time, urllib.request
from pathlib import Path
from datetime import datetime, timedelta
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
BENCH = json.loads((HERE / 'benchmark.json').read_text())
OUT = Path(os.environ.get('OWNERSHIP_OUTPUT', 'outputs/parallel/ownership'))
OUT.mkdir(parents=True, exist_ok=True)
DEADLINE = time.monotonic() + 85
REQUESTS = []
REPORT = {'production_changed': False, 'benchmark_cutoff': BENCH['benchmark_cutoff'], 'nasdaq': {}, 'sec_feim': {}, 'requests': REQUESTS}

def number(v):
    try: return float(re.sub(r'[^0-9.eE+-]', '', str(v)))
    except (ValueError, TypeError): return None

def fetch(url, key, xml=False):
    if time.monotonic() > DEADLINE or len(REQUESTS) >= 20: raise RuntimeError('REQUEST_OR_TIME_CAP')
    sec = 'sec.gov' in url
    headers = {'User-Agent': ('AI-Screener/ownership-trial ' + os.environ.get('SEC_CONTACT_EMAIL','michaelmt8665@gmail.com')) if sec else 'Mozilla/5.0', 'Accept': 'application/json,text/xml,*/*', 'Accept-Encoding': 'identity'}
    if not sec: headers.update({'Origin': 'https://www.nasdaq.com', 'Referer': 'https://www.nasdaq.com/'})
    start = time.monotonic(); record = {'url': url, 'fetched_at': datetime.now().astimezone().isoformat()}; REQUESTS.append(record)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=min(5, max(1, DEADLINE-time.monotonic()))) as r:
            body = r.read(8000001); record['http_status'] = r.status
        if len(body) > 8000000: raise RuntimeError('BODY_CAP')
        (OUT / (key+'.gz')).write_bytes(gzip.compress(body))
        return body if xml else json.loads(body)
    except Exception as e:
        record['error'] = str(e); raise
    finally: record['seconds'] = round(time.monotonic()-start, 2)

def comparison(value, reference, tolerance):
    benchmark = number(reference)
    if value is None or benchmark is None: return {'candidate': value, 'benchmark': benchmark, 'status': 'MISSING'}
    difference = value-benchmark
    return {'candidate': value, 'benchmark': benchmark, 'difference_pp': difference, 'status': 'PASS' if abs(difference)<=tolerance else 'FAIL', 'tolerance_pp': tolerance}

for symbol, benchmark in BENCH['rows'].items():
    result = {'source': 'Nasdaq institutional holdings', 'status': 'UNTESTED', 'date_alignment': 'CURRENT_PROVIDER_VS_SEP30_BENCHMARK; NOT_POINT_IN_TIME'}
    REPORT['nasdaq'][symbol] = result
    try:
        payload = fetch('https://api.nasdaq.com/api/company/'+symbol+'/institutional-holdings?limit=1000&type=TOTAL&sortColumn=marketValue&sortOrder=DESC', 'nasdaq_'+symbol)
        data = payload.get('data')
        if not data: raise RuntimeError('NO_DATA')
        summary = data.get('ownershipSummary') or {}
        ownership = number((summary.get('SharesOutstandingPCT') or {}).get('value'))
        result['Institutional Ownership'] = comparison(ownership, benchmark['Institutional Ownership'], 3)
        transaction = data.get('holdingsTransactions') or {}
        rows = (transaction.get('table') or {}).get('rows') or []
        total = number(transaction.get('totalRecords'))
        total_shares = number(transaction.get('sharesHeld'))
        # sharesHeld can contain text ('123 Total Shares Held'); never parse digits in prose.
        if isinstance(transaction.get('sharesHeld'),str):
            m = re.match(r'^([\d,]+)',transaction['sharesHeld']); total_shares = number(m.group(1)) if m else None
        dates = sorted({str(r.get('date')) for r in rows if r.get('date')})
        valid = [r for r in rows if number(r.get('sharesChange')) is not None]
        complete = total is not None and len(rows) == int(total) and len(valid) == len(rows)
        sold_out = None
        for r in (data.get('newSoldOutPositions') or {}).get('rows') or []:
            if 'sold out' in str(r.get('positions','')).lower(): sold_out = number(r.get('shares'))
        result.update({'holder_rows': len(rows), 'holder_total': total, 'all_holder_rows_complete': complete, 'holding_dates': dates, 'sold_out_shares': sold_out, 'current_shares': total_shares})
        # Aggregate only one date with every holder; add disposed positions missing from current holders.
        if complete and len(dates)==1 and total_shares is not None and sold_out is not None:
            net = sum(number(r['sharesChange']) for r in valid)-sold_out
            previous = total_shares-net
            candidate = 100*net/previous if previous>0 else None
            result['Institutional Transactions'] = comparison(candidate, benchmark['Institutional Transactions'], 2)
            result['transaction_components'] = {'net_shares':net,'prior_shares':previous,'definition':'all_current_holder_changes_minus_sold_out / reconstructed_prior_shares'}
        else: result['Institutional Transactions'] = {'status':'INCOMPLETE_OR_MIXED_PERIODS; NO_FORCED_PERCENTAGE'}
        result['status'] = 'TESTED'
    except Exception as e: result.update({'status':'FAILED_SOURCE','error':str(e)})

def text(root,path): return root.findtext(path, '').strip()

try:
    cutoff = datetime.fromisoformat(BENCH['benchmark_cutoff'])
    start_date = (cutoff-timedelta(days=180)).date().isoformat()
    data = fetch('https://data.sec.gov/submissions/CIK0000039020.json','feim_submissions')
    if 'FREQUENCY' not in str(data.get('name','')).upper(): raise RuntimeError('CIK_IDENTITY_MISMATCH')
    recent=data['filings']['recent']; indexes=[]
    for i,form in enumerate(recent['form']):
        accepted=recent.get('acceptanceDateTime',[])[i]
        if accepted and datetime.fromisoformat(accepted.replace('Z','+00:00')) > cutoff: continue
        if form in ('4','4/A') and start_date <= recent['filingDate'][i] <= cutoff.date().isoformat(): indexes.append(i)
    if len(indexes)>6: raise RuntimeError('FORM4_CAP_NO_COMPLETE_WINDOW')
    transactions=[]; holdings={}; flags=[]
    for i in indexes:
        accession=recent['accessionNumber'][i]; primary=recent['primaryDocument'][i].split('/')[-1]
        url='https://www.sec.gov/Archives/edgar/data/39020/'+accession.replace('-','')+'/'+primary
        root=ET.fromstring(fetch(url,'feim_form4_'+str(i),xml=True))
        if root.tag != 'ownershipDocument': raise RuntimeError('NOT_RAW_FORM4_XML')
        owners=[text(o,'reportingOwnerId/rptOwnerCik') for o in root.findall('reportingOwner')]
        if len(owners)!=1: flags.append('JOINT_REPORTING_OWNERS_NOT_DUPLICATED')
        if recent['form'][i]=='4/A': flags.append('AMENDMENTS_REQUIRE_RECONCILIATION')
        for row in root.findall('./nonDerivativeTable/nonDerivativeTransaction'):
            date=text(row,'transactionDate/value')
            if not start_date <= date <= cutoff.date().isoformat(): continue
            code=text(row,'transactionCoding/transactionCode'); shares=number(text(row,'transactionAmounts/transactionShares/value'))
            ad=text(row,'transactionAmounts/transactionAcquiredDisposedCode/value'); post=number(text(row,'postTransactionAmounts/sharesOwnedFollowingTransaction/value'))
            security=text(row,'securityTitle/value'); direct=text(row,'ownershipNature/directOrIndirectOwnership/value')
            record={'accession':accession,'owners':owners,'transaction_date':date,'code':code,'shares':shares,'acquired_disposed':ad,'post_shares':post,'security':security,'direct_indirect':direct,'source':url}
            transactions.append(record)
            key=(tuple(owners),security,direct)
            # Preserve account distinction uncertainty; joint owner row represents one holding, not one per owner.
            if post is not None and (key not in holdings or date > holdings[key][0]): holdings[key]=(date,post)
    by_code={}
    for row in transactions:
        if row['shares'] is not None: by_code[row['code']]=by_code.get(row['code'],0)+(row['shares'] if row['acquired_disposed']=='A' else -row['shares'])
    REPORT['sec_feim']={'status':'COMPLETE_RECENT_INDEX_WINDOW_ONLY','filings':len(indexes),'oldest_recent_index_filing':min(recent['filingDate']),'transactions':transactions,'net_by_code':by_code,'known_reporting_owner_latest_holdings':sum(x[1] for x in holdings.values()),'flags':sorted(set(flags+['FORM3_ONLY_HOLDERS_UNOBSERVED','SAME_OWNER_MULTIPLE_ACCOUNTS_UNRESOLVED'])),'Insider Ownership':{'status':'NO_VERIFIED_TOTAL_OWNERSHIP_DENOMINATOR; DO_NOT_PROMOTE'},'Insider Transactions':{'status':'NO_VERIFIED_OPENING_TOTAL_INSIDER_HOLDINGS; DO_NOT_PROMOTE'},'benchmark':{k:BENCH['rows']['FEIM'][k] for k in ('Insider Ownership','Insider Transactions')}}
except Exception as e: REPORT['sec_feim']={'status':'FAILED_SOURCE','error':str(e)}

(OUT/'report.json').write_text(json.dumps(REPORT,indent=2))
print(json.dumps({'nasdaq':{k:{'status':v['status'],'ownership':v.get('Institutional Ownership'),'transactions':v.get('Institutional Transactions')} for k,v in REPORT['nasdaq'].items()},'sec_feim':{k:v for k,v in REPORT['sec_feim'].items() if k!='transactions'},'requests':len(REQUESTS)}))
