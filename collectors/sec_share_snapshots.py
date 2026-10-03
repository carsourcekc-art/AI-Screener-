"""SEC share snapshots. Never infer issuer capitalization from a ticker quote alone."""
from html.parser import HTMLParser
import re

TAGS = {'EntityCommonStockSharesOutstanding', 'CommonStockSharesOutstanding'}
FORMATS = {'', 'num-dot-decimal', 'numdotdecimal'}

class SnapshotParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.contexts, self.units, self.facts, self.security = {}, {}, [], []
        self.context = self.unit = self.capture = None
        self.stack = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'xbrli:context': self.context = {'id': a.get('id'), 'members': []}
        elif tag == 'xbrli:unit': self.unit = {'id': a.get('id')}
        elif self.context is not None and tag in ('xbrli:instant', 'xbrldi:explicitmember'):
            self.capture = {'tag': tag, 'attrs': a, 'text': []}
        elif self.unit is not None and tag == 'xbrli:measure':
            self.capture = {'tag': tag, 'attrs': a, 'text': []}
        elif tag in ('ix:nonfraction', 'ix:nonnumeric'):
            self.stack.append({'element': tag, **a, 'text': []})
    def handle_data(self, text):
        if self.capture: self.capture['text'].append(text)
        for fact in self.stack: fact['text'].append(text)
    def handle_endtag(self, tag):
        if self.capture and tag == self.capture['tag']:
            text = ''.join(self.capture['text']).strip()
            if tag == 'xbrli:instant': self.context['as_of'] = text
            elif tag == 'xbrldi:explicitmember':
                self.context['members'].append({'axis': self.capture['attrs'].get('dimension'), 'member': text})
            else: self.unit['measure'] = text
            self.capture = None
        elif tag == 'xbrli:context' and self.context is not None:
            self.contexts[self.context['id']] = self.context; self.context = None
        elif tag == 'xbrli:unit' and self.unit is not None:
            self.units[self.unit['id']] = self.unit; self.unit = None
        elif tag in ('ix:nonfraction', 'ix:nonnumeric') and self.stack:
            fact = self.stack.pop(); fact['text'] = ''.join(fact['text']).strip()
            name = fact.get('name', '').split(':')[-1]
            if name in TAGS: self.facts.append(fact)
            elif name in ('TradingSymbol', 'Security12bTitle'): self.security.append(fact)


def extract_share_snapshots(html, cutoff):
    p = SnapshotParser(); p.feed(html)
    seen, conflicts = {}, []
    for f in p.facts:
        c = p.contexts.get(f.get('contextref'), {})
        as_of = c.get('as_of')
        measure = p.units.get(f.get('unitref'), {}).get('measure', '')
        text = re.sub(r'[\s,\u200b]', '', f['text'])
        if not as_of or as_of > cutoff or measure.split(':')[-1].lower() != 'shares': continue
        if f.get('format', '').split(':')[-1].lower() not in FORMATS: continue
        if not re.fullmatch(r'\d+(?:\.\d+)?', text): continue
        value = float(text) * 10 ** int(f.get('scale', 0))
        if f.get('sign') == '-' or value <= 0: continue
        members = sorted(c['members'], key=lambda m: (m['axis'] or '', m['member']))
        # Segment dimensions other than share class are not total issuer share counts.
        if any('ClassOfStockAxis' not in (m['axis'] or '') for m in members): continue
        row = {'shares': value, 'as_of': as_of, 'members': members,
               'context_id': c['id'], 'tag': f['name']}
        key = (row['tag'], as_of, tuple((m['axis'], m['member']) for m in members))
        if key in seen and seen[key]['shares'] != value: conflicts.append(key)
        seen[key] = row
    security = [{**f, 'members': p.contexts.get(f.get('contextref'), {}).get('members', [])}
                for f in p.security]
    return {'status': 'CONFLICTING_SHARE_FACTS' if conflicts else 'OK' if seen else 'NO_USABLE_SHARE_FACTS',
            'snapshots': list(seen.values()), 'security': security,
            'conflicts': [str(x) for x in conflicts]}


def select_snapshot(data, concept, member=None):
    """Exact member selector. No aggregate + class double-counting."""
    rows = [r for r in data['snapshots'] if r['tag'].split(':')[-1] == concept
            and ([m['member'] for m in r['members']] == [member] if member else not r['members'])]
    return max(rows, key=lambda r: r['as_of']) if rows else None


def share_candidates(data, price, float_shares, listed_member=None, cap_members=None):
    """An explicit economic basis is required for multiclass capitalization."""
    if data['status'] != 'OK': return {'status': data['status']}
    listed = select_snapshot(data, 'EntityCommonStockSharesOutstanding', listed_member)
    quarter = select_snapshot(data, 'CommonStockSharesOutstanding', listed_member)
    result = {'status': 'OK', 'listed_shares': listed, 'float_denominator': quarter,
              'float_pct': 100 * float_shares / quarter['shares'] if quarter else None}
    members = cap_members if cap_members is not None else [listed_member]
    cap_rows = [select_snapshot(data, 'EntityCommonStockSharesOutstanding', m) for m in members]
    if all(cap_rows) and len({r['as_of'] for r in cap_rows}) == 1:
        result['market_cap'] = sum(r['shares'] for r in cap_rows) * price
        result['market_cap_components'] = cap_rows
    else: result['market_cap_status'] = 'MISSING_OR_MIXED_DATE_CLASSES'
    if result.get('float_pct') is not None and result['float_pct'] > 100: result['float_status'] = 'FLOAT_EXCEEDS_LISTED_SHARES'
    return result

# Reviewed economic basis; these identifiers are not financial constants.
SHARE_POLICIES = {
    'WTTR': {'cik': 1693256, 'listed_member': 'us-gaap:CommonClassAMember',
             'cap_members': ['us-gaap:CommonClassAMember'],
             'policy': 'listed_Class_A_only_B_units_separate_v1'},
    'CRCT': {'cik': 1828962, 'listed_member': 'us-gaap:CommonClassAMember',
             'cap_members': ['us-gaap:CommonClassAMember','us-gaap:CommonClassBMember'],
             'policy': 'A_B_identical_economic_rights_v1'},
}


def _sec_exception_evidence(ticker, client, cutoff, user_agent):
    """At most two HTTP calls per configured issuer; immutable accession cache."""
    import gzip, json, time
    from datetime import datetime, timezone
    from pathlib import Path
    policy = SHARE_POLICIES[ticker]
    cache = Path(client.cache_dir) / 'sec_share_classes'
    cache.mkdir(parents=True, exist_ok=True)
    day = str(cutoff)[:10]
    # Repeated early/late applications in one collector process need zero HTTP calls.
    memo = getattr(client, '_share_exception_evidence', {})
    client._share_exception_evidence = memo
    key = (ticker, str(cutoff))
    if key in memo: return memo[key]
    headers = {'User-Agent': user_agent, 'Accept-Encoding': 'gzip, deflate'}
    index_path = cache / f'{ticker}_index_{day}.json'
    if index_path.exists():
        index = json.loads(index_path.read_text())
    else:
        url = f"https://data.sec.gov/submissions/CIK{policy['cik']:010d}.json"
        requested = client.request(url, headers=headers, name=f'sec_share_submissions_{ticker}')
        if requested is None: return None
        payload, index_meta = requested
        if str(payload.get('cik', '')).lstrip('0') != str(policy['cik']):
            raise ValueError('SEC issuer CIK mismatch')
        if ticker not in payload.get('tickers', []):
            raise ValueError('Listed ticker not verified by SEC submissions')
        index = {'payload': payload, 'metadata': index_meta}
        index_path.write_text(json.dumps(index))
    payload = index['payload']
    if ticker not in payload.get('tickers', []): raise ValueError('Cached ticker mismatch')
    recent = payload.get('filings', {}).get('recent', {})
    filings = []
    for i, form in enumerate(recent.get('form', [])):
        filing = {k: v[i] for k,v in recent.items() if isinstance(v,list) and i<len(v)}
        if form not in ('10-K','10-Q') or filing.get('filingDate','9999')>day: continue
        acceptance = filing.get('acceptanceDateTime')
        if acceptance and len(str(cutoff))>10:
            a=datetime.fromisoformat(acceptance.replace('Z','+00:00'))
            c=datetime.fromisoformat(str(cutoff).replace('Z','+00:00'))
            if c.tzinfo is None: c=c.replace(tzinfo=timezone.utc)
            if a>c: continue
        filings.append(filing)
    if not filings: return None
    filing = max(filings,key=lambda f:(f['filingDate'],f.get('acceptanceDateTime','')))
    # Old filings are preserved as evidence, but are not promoted into current screening.
    if (datetime.fromisoformat(day)-datetime.fromisoformat(filing['reportDate'])).days>200:
        raise ValueError('SEC share period older than 200 days')
    accession=filing['accessionNumber']; document=filing['primaryDocument']
    if '/' in document or not document.lower().endswith(('.htm','.html')):
        raise ValueError('Unexpected SEC primary document')
    url=f"https://www.sec.gov/Archives/edgar/data/{policy['cik']}/{accession.replace('-','')}/{document}"
    path=cache/f'{accession}.html.gz'
    meta_path=cache/f'{accession}.meta.json'
    if path.exists() and meta_path.exists():
        html=gzip.open(path,'rt',encoding='utf-8').read();meta=json.loads(meta_path.read_text())
    else:
        remaining=client.deadline-time.monotonic()
        if remaining<=0: raise TimeoutError('Share exception time budget exhausted')
        response=client.http.get(url,headers=headers,timeout=min(10,max(.1,remaining)))
        response.raise_for_status()
        if len(response.content)>10_000_000: raise ValueError('SEC filing exceeds bounded size')
        html=response.text
        meta={'source_url':url,'fetched_at':datetime.now(timezone.utc).isoformat(),
              'http_status':response.status_code}
        with gzip.open(path,'wt',encoding='utf-8') as handle: handle.write(html)
        meta_path.write_text(json.dumps(meta))
    # Raw filing is saved per run even when read from accession cache.
    evidence_path=Path(client.out)/f'sec_share_filing_{ticker}_{accession}.html.gz'
    with gzip.open(evidence_path,'wt',encoding='utf-8') as handle: handle.write(html)
    data=extract_share_snapshots(html,day)
    evidence={'data':data,'filing':filing,'metadata':{**meta,'source':'SEC filing share classes',
              'accession_number':accession,'filing_date':filing['filingDate'],
              'source_asof':filing['reportDate'],'raw_response':client.reference(evidence_path),
              'class_policy':policy['policy']}}
    memo[key]=evidence
    return evidence


def apply_share_exceptions(frame, client, cutoff=None, SEC_user_agent=None):
    """Promote two reviewed issuer exceptions only, preserving unavailable values.

    Place once immediately after TradingView float prefilter enrichment and again
    after legacy enrichment. The second call uses in-process evidence, zero HTTP.
    No broad universe requests; no unreviewed multiclass substitutions.
    """
    import math, os
    cutoff=str(cutoff if cutoff is not None else client.cutoff)
    identity=SEC_user_agent or os.environ.get('SEC_USER_AGENT') or (
        'AI-Screener/1.0 '+os.environ.get('SEC_CONTACT_EMAIL','michaelmt8665@gmail.com'))
    def number(value):
        try:
            n=float(value);return n if math.isfinite(n) else None
        except (ValueError,TypeError): return None
    for index,row in frame.iterrows():
        ticker=str(row.get('Ticker') or row.get('Yahoo Ticker') or '').upper().replace('-','.')
        if ticker not in SHARE_POLICIES: continue
        try:
            evidence=_sec_exception_evidence(ticker,client,cutoff,identity)
            if not evidence: continue
            price=number(row.get('Price'));float_shares=number(row.get('Shares Float'))
            if price is None or price<=0: continue
            policy=SHARE_POLICIES[ticker]
            c=share_candidates(evidence['data'],price,float_shares or 0,
                listed_member=policy['listed_member'],cap_members=policy['cap_members'])
            if c.get('status')!='OK': raise ValueError(c.get('status'))
            meta=evidence['metadata'];listed=c.get('listed_shares');quarter=c.get('float_denominator')
            fields=[('Shares Outstanding',listed['shares'] if listed else None,'shares',listed),
                    ('Market Cap',c.get('market_cap'),'USD',{'as_of':listed['as_of']} if listed else None)]
            if float_shares is not None and float_shares>=0 and c.get('float_status')!='FLOAT_EXCEEDS_LISTED_SHARES':
                fields.append(('Float %',c.get('float_pct'),'percentage_points',quarter))
            for field,value,unit,snapshot in fields:
                if value is None: continue
                record=client.replace(frame,index,ticker,field,value,
                    {**meta,'unit':unit,'source_asof':snapshot['as_of'],
                     'components':c.get('market_cap_components') if field=='Market Cap' else snapshot,
                     'price_asof':str(client.target) if field=='Market Cap' else None,
                     'float_source':row.get('Float Source') if field=='Float %' else None,
                     'float_numerator_shares':float_shares if field=='Float %' else None,
                     'float_asof':row.get('Float Date') if field=='Float %' else None},
                    'sec_share_classes_'+policy['policy'],period_end=snapshot['as_of'])
                if record['used_candidate']:
                    frame.loc[index,field+' Source']='SEC reviewed share classes'
                    frame.loc[index,field+' As Of']=snapshot['as_of']
            if quarter: frame.loc[index,'Float Denominator Shares']=quarter['shares']
            if listed: frame.loc[index,'Listed Class Shares']=listed['shares']
        except Exception as exc:
            client.errors.append({'ticker':ticker,'source':'SEC share exceptions',
                                  'status':'SOURCE_OR_DEFINITION_UNAVAILABLE','error_type':type(exc).__name__})
    return frame
