"""Offline SEC duration candidates. No requests and no benchmark-dependent choices."""
from datetime import date,timedelta
FORMS={'10-K','10-Q','10-K/A','10-Q/A','20-F','20-F/A','40-F'}
def days(r): return (date.fromisoformat(r['end'])-date.fromisoformat(r['start'])).days+1

def facts(payload,tag,unit,cutoff):
    groups={}
    for r in payload.get('facts',{}).get('us-gaap',{}).get(tag,{}).get('units',{}).get(unit,[]):
        if r.get('form') not in FORMS or not r.get('filed') or r['filed']>cutoff or r.get('end','9999')>cutoff:continue
        groups.setdefault((r.get('start'),r.get('end')),[]).append(r)
    out=[]
    for interval,rows in groups.items():
        last=max(x['filed'] for x in rows);current=[x for x in rows if x['filed']==last]
        if len({x['val'] for x in current})==1:out.append(current[-1])
    return out

def latest_report_end(payload,cutoff):
    ends=[]
    for tag in ['Assets','LiabilitiesAndStockholdersEquity','StockholdersEquity']:
        ends.extend(r['end'] for r in facts(payload,tag,'USD',cutoff) if not r.get('start'))
    return max(ends) if ends else None


def precise_quarter_eps(payload,cutoff, allow_fiscal_transition=False):
    latest=latest_report_end(payload,cutoff)
    income=None
    for tag in ['NetIncomeLossAvailableToCommonStockholdersDiluted','NetIncomeLossAvailableToCommonStockholdersBasic','NetIncomeLoss']:
        rows=[r for r in facts(payload,tag,'USD',cutoff) if r.get('start') and 70<=days(r)<=110]
        cur=[r for r in rows if r['end']==latest]
        if cur:income=(tag,cur[0],rows);break
    if not income:return {'status':'MISSING_CURRENT_QUARTER_INCOME'}
    tag,cur,rows=income
    prior=[r for r in rows if 350<=(date.fromisoformat(cur['end'])-date.fromisoformat(r['end'])).days<=380 and abs(days(r)-days(cur))<=8]
    transition=False
    if len(prior)!=1 and allow_fiscal_transition:
        transition_filings=[r for tagdata in payload.get('facts',{}).get('us-gaap',{}).values() for unitrows in tagdata.get('units',{}).values() for r in unitrows if r.get('form')=='10-KT' and r.get('filed','9999')<=cutoff]
        if transition_filings:
            prior=[r for r in rows if 330<=(date.fromisoformat(cur['end'])-date.fromisoformat(r['end'])).days<=405 and abs(days(r)-days(cur))<=8]
            transition=len(prior)==1
    if len(prior)!=1:return {'status':'MISSING_OR_AMBIGUOUS_PRIOR_QUARTER'}
    old=prior[0];shares=facts(payload,'WeightedAverageNumberOfDilutedSharesOutstanding','shares',cutoff)
    def match(r):
        x=[s for s in shares if (s.get('start'),s.get('end'),s.get('accn'))==(r['start'],r['end'],r['accn'])]
        return x[0] if len(x)==1 and x[0]['val']>0 else None
    cs,ps=match(cur),match(old)
    if not cs or not ps:return {'status':'MISSING_SAME_FILING_DILUTED_SHARES'}
    a,b=cur['val']/cs['val'],old['val']/ps['val']
    if not b:return {'status':'ZERO_BASE_EPS'}
    return {'status':'CALCULATED_REQUIRES_DILUTED_INCOME_RECONCILIATION' if tag=='NetIncomeLoss' else 'CALCULATED','value':100*(a-b)/abs(b),'current_eps':a,'prior_eps':b,'income_tag':tag,'components':[cur,old,cs,ps],'end':latest,'fiscal_calendar_changed':transition,'same_calendar_period':not transition}


def sec_fiscal_transition_eps(payload, cutoff, ticker):
    """Only the validated LFCR loss quarters. Other issuers keep existing sources."""
    if ticker != 'LFCR':
        return {'status': 'UNVALIDATED_ISSUER'}
    candidate = precise_quarter_eps(payload, cutoff, allow_fiscal_transition=True)
    if not candidate.get('fiscal_calendar_changed'):
        return {'status': 'NO_VERIFIED_FISCAL_CALENDAR_CHANGE'}
    if candidate.get('income_tag') != 'NetIncomeLossAvailableToCommonStockholdersBasic':
        return {'status': 'UNVALIDATED_INCOME_BASIS'}
    if candidate.get('current_eps', 0) >= 0 or candidate.get('prior_eps', 0) >= 0:
        return {'status': 'UNVALIDATED_PROFIT_OR_SIGN_CHANGE'}
    candidate['status'] = 'OK'
    candidate['definition'] = 'fiscal_quarter_yoy_unrounded_common_loss_per_diluted_weighted_share_v1'
    return candidate


def apply_sec_fiscal_eps(frame, client):
    for index,row in frame.iterrows():
        ticker=str(row.get('Ticker') or row.get('Yahoo Ticker') or '').upper()
        evidence=row.get('SEC EPS Fiscal Transition Evidence')
        if ticker!='LFCR' or not isinstance(evidence,dict):continue
        candidate=evidence.get('candidate',{})
        if candidate.get('status')!='OK':continue
        meta={**evidence.get('metadata',{}),'source':'SEC fiscal transition common-loss EPS','unit':'percentage_points','fiscal_calendar_changed':True,'same_calendar_period':False,'components':candidate['components']}
        client.replace(frame,index,ticker,'EPS Growth Quarter Over Quarter',candidate['value'],meta,candidate['definition'],period_end=candidate['end'])
    return frame
