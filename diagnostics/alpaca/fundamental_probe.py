"""Bounded diagnostic SEC trials. No production screener fields are changed."""
from datetime import datetime, timezone
from html.parser import HTMLParser
import hashlib
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET

DEFAULT_CUTOFF = '2026-09-29T19:31:58-04:00'
DEFAULT_USER_AGENT = 'AI-Screener diagnostic/1.0 (thedukeryan; https://github.com/thedukeryan/AI-Screener-)'
PINNED_CIKS = {'WTTR':1693256,'CRCT':1828962,'SAIC':1571123,'FEIM':39020,'LTRX':1114925}
BENCHMARK = {'WTTR': {'price': 19.34, 'market_cap': 2493760000, 'basis': 'Class A'},
             'CRCT': {'price': 6.41, 'market_cap': 1342540000, 'basis': 'Class A + Class B'}}

class _Text(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []
    def handle_data(self, data):
        self.parts.append(data)

def parse_share_cover(html, ticker):
    parser = _Text(); parser.feed(html)
    text = re.sub(r'\s+', ' ', ' '.join(parser.parts))
    patterns = {
        'WTTR': r'As of ([A-Za-z]+ \d{1,2}, \d{4}), the registrant had ([\d,]+) shares of Class A common stock and ([\d,]+) shares of Class B common stock outstanding',
        'CRCT': r'As of ([A-Za-z]+ \d{1,2}, \d{4}), the registrant had ([\d,]+) shares of Class A Common Stock,? and ([\d,]+) shares of Class B Common Stock,? outstanding'}
    match = re.search(patterns[ticker], text, re.I)
    if not match:
        return {'status': 'unparsed', 'float_status': 'not sourced'}
    asof = datetime.strptime(match.group(1), '%B %d, %Y').date().isoformat()
    a, b = (int(v.replace(',', '')) for v in match.groups()[1:])
    benchmark = BENCHMARK[ticker]
    # Explicit issuer-specific diagnosis, not a universal share-class formula.
    basis_shares = a if ticker == 'WTTR' else a + b
    cap = basis_shares * benchmark['price']
    return {'status': 'parsed', 'shares_asof': asof, 'class_a': a, 'class_b': b,
            'market_cap_basis': benchmark['basis'], 'benchmark': benchmark,
            'benchmark_file': 'finviz (14).csv (2026-09-29 comparison)',
            'derived_market_cap': cap, 'relative_error_pct': (cap / benchmark['market_cap'] - 1) * 100,
            'excerpt': match.group(0), 'float_status': 'not sourced; outstanding shares are not float'}

def parse_form4(xml):
    root = ET.fromstring(xml)
    # Namespaces are stripped only for reading; the original XML is preserved.
    for node in root.iter():
        node.tag = node.tag.rsplit('}', 1)[-1]
    def value(node, path):
        return node.findtext(path)
    def number(raw):
        try: return float(raw.replace(',', '')) if raw else None
        except ValueError: return None
    records = []
    for node in root.findall('.//nonDerivativeTransaction'):
        shares = number(value(node, './transactionAmounts/transactionShares/value'))
        price = number(value(node, './transactionAmounts/transactionPricePerShare/value'))
        code = value(node, './transactionCoding/transactionCode')
        side = value(node, './transactionAmounts/transactionAcquiredDisposedCode/value')
        expected_side = {'P': 'A', 'S': 'D'}.get(code)
        purchase_sale = expected_side is not None and side == expected_side and shares is not None
        records.append({'security_title': value(node, './securityTitle/value'),
                        'transaction_date': value(node, './transactionDate/value'),
                        'code': code, 'acquired_disposed': side, 'shares': shares, 'price': price,
                        'ownership': value(node, './ownershipNature/directOrIndirectOwnership/value'),
                        'footnote_ids': [x.get('id') for x in node.findall('.//footnoteId')],
                        'private_or_trading_plan_status': 'unknown from transaction code alone',
                        'purchase_sale_ps': purchase_sale,
                        'signed_purchase_sale_shares': (shares if code == 'P' else -shares) if purchase_sale else None,
                        'signed_purchase_sale_value': (shares * price if code == 'P' else -shares * price) if purchase_sale and price is not None else None})
    return {'issuer_ticker': root.findtext('./issuer/issuerTradingSymbol'),
            'issuer_name': root.findtext('./issuer/issuerName'), 'period_of_report': root.findtext('./periodOfReport'),
            'owners': [n.findtext('./reportingOwnerId/rptOwnerName') for n in root.findall('./reportingOwner')],
            'transactions': records,
            'footnotes': [{'id': n.get('id'), 'text': ''.join(n.itertext())} for n in root.findall('./footnotes/footnote')],
            'insider_percent_status': 'not sourced; sample Form4 flow is not Finviz insider transaction percentage',
            'coverage': 'at most two filings; no complete-window net-flow or ownership estimate; P/S can include private trades'}

def _before_cutoff(row, cutoff):
    accepted = row.get('acceptanceDateTime')
    if accepted:
        try:
            parsed = datetime.fromisoformat(accepted.replace('Z', '+00:00'))
            if parsed.tzinfo is None: return False
            return parsed <= cutoff
        except ValueError: return False
    # Same-day missing acceptance time cannot establish information availability.
    return row.get('filingDate', '9999') < cutoff.date().isoformat()

def parse_whole_entity_shares(facts, cutoff, submission_rows):
    # Whole-entity fact is not listed-class shares/float; never substitute automatically.
    allowed = {r['accessionNumber'] for r in submission_rows if _before_cutoff(r, cutoff)}
    candidates = []
    for namespace, tag in [('dei','EntityCommonStockSharesOutstanding'),('us-gaap','CommonStockSharesOutstanding')]:
        for record in facts.get('facts',{}).get(namespace,{}).get(tag,{}).get('units',{}).get('shares',[]):
            if record.get('accn') not in allowed or record.get('end','9999') > cutoff.date().isoformat(): continue
            candidates.append(dict(record, namespace=namespace, tag=tag))
    if not candidates: return {'source_data_status':'partial','status':'no eligible whole-entity shares','float_status':'not sourced'}
    latest = max(candidates,key=lambda r:(r['end'],r.get('filed','')))
    age = (cutoff.date() - datetime.fromisoformat(latest['end']).date()).days
    return {'source_data_status':'partial','status':'current whole-entity only' if age<=200 else 'stale; not accepted',
            'accepted_value':latest['val'] if age<=200 else None, 'latest_fact':latest,
            'scope':'whole entity, not class-specific; no market-cap or float replacement', 'float_status':'not sourced'}

def run_probe(cutoff=DEFAULT_CUTOFF, user_agent=None):
    """Return results + raw evidence; <=14 HTTP requests, timeout10s, timebox160s."""
    cutoff_dt = datetime.fromisoformat(cutoff.replace('Z', '+00:00'))
    if cutoff_dt.tzinfo is None: raise ValueError('cutoff must include timezone')
    started = time.monotonic(); last_call = 0.0; archive_blocked = False
    output = {'cutoff': cutoff, 'retrieved_at': datetime.now(timezone.utc).isoformat(),
              'identity_source': 'pinned sample CIKs; live SEC submissions ticker+CIK verification required',
              'results': {}, 'raw': {}, 'requests': [], 'scope': 'diagnostic only; no float/insider percentage replacement'}
    def fetch(url):
        nonlocal last_call
        if len(output['requests']) >= 14: raise TimeoutError('14-request diagnostic cap reached')
        if time.monotonic() - started > 150: raise TimeoutError('diagnostic timebox reached')
        pause = max(0, 0.2 - (time.monotonic() - last_call))
        if pause: time.sleep(pause)
        last_call = time.monotonic()
        req = urllib.request.Request(url, headers={'User-Agent': user_agent or DEFAULT_USER_AGENT,
                                                   'Accept-Encoding': 'identity'})
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                body = response.read(8 * 1024 * 1024 + 1)
                if len(body) > 8 * 1024 * 1024: raise ValueError('response exceeds8MiB')
                text = body.decode('utf-8', errors='replace')
                output['raw'][url] = text
                output['requests'].append({'url': url, 'status': response.status,
                    'seconds': round(time.monotonic() - last_call, 3), 'bytes': len(body),
                    'sha256': hashlib.sha256(body).hexdigest()})
                return text
        except Exception as exc:
            output['requests'].append({'url': url, 'error': str(exc)[:300]})
            raise
    ciks = dict(PINNED_CIKS)
    for ticker in ['WTTR', 'CRCT', 'SAIC', 'FEIM', 'LTRX']:
        result = {'ticker': ticker, 'filings': []}; output['results'][ticker] = result
        try:
            cik = ciks[ticker]; result['cik'] = cik
            submissions_url = f'https://data.sec.gov/submissions/CIK{cik:010}.json'
            submissions = json.loads(fetch(submissions_url))
            if int(submissions.get('cik',0)) != cik or ticker not in [str(x).upper() for x in submissions.get('tickers',[])]:
                raise ValueError('SEC submissions issuer ticker/CIK mismatch')
            result['issuer_identity_verified'] = True
            result['issuer_name'] = submissions.get('name')
            recent = submissions['filings']['recent']
            rows = [{k: v[i] for k, v in recent.items() if len(v) > i}
                    for i in range(len(recent['accessionNumber']))]
            wanted, limit = ('10-Q', 1) if ticker in BENCHMARK else ('4', 2)
            eligible = [r for r in rows if r['form'] == wanted and _before_cutoff(r, cutoff_dt)][:limit]
            for row in eligible:
                document = row['primaryDocument'].split('/')[-1] if wanted == '4' else row['primaryDocument']
                accession = row['accessionNumber'].replace('-', '')
                url = f'https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{document}'
                evidence = {'source_url': url, 'accession': row['accessionNumber'], 'filed': row['filingDate'],
                            'accepted_at': row.get('acceptanceDateTime'), 'form': wanted}
                try:
                    if archive_blocked: raise RuntimeError('SEC archive blocked earlier; no repeat requests')
                    body = fetch(url)
                    parsed = parse_share_cover(body, ticker) if wanted == '10-Q' else parse_form4(body)
                    if wanted == '10-Q' and parsed.get('shares_asof', '9999') > cutoff_dt.date().isoformat():
                        parsed = {'status': 'rejected future share asof'}
                    if wanted == '4' and parsed.get('issuer_ticker', '').upper() != ticker:
                        parsed = {'status': 'rejected issuer identity mismatch'}
                    evidence['parsed'] = parsed
                    evidence['source_data_status'] = 'success' if parsed.get('status','parsed') == 'parsed' else 'partial'
                except Exception as exc:
                    evidence['error'] = str(exc)[:300]
                    if getattr(exc,'code',None) == 403: archive_blocked = True
                    evidence['source_data_status'] = 'blocked' if archive_blocked else 'failed'
                result['filings'].append(evidence)
            if ticker in BENCHMARK and not any(f.get('source_data_status') == 'success' for f in result['filings']):
                facts_url = f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010}.json'
                try:
                    facts = json.loads(fetch(facts_url))
                    result['whole_entity_share_fallback'] = parse_whole_entity_shares(facts, cutoff_dt, rows)
                    result['whole_entity_share_fallback']['source_url'] = facts_url
                except Exception as exc:
                    result['whole_entity_share_fallback'] = {'source_data_status':'blocked' if getattr(exc,'code',None)==403 else 'failed', 'error':str(exc)[:300], 'source_url':facts_url}
            result['source_data_status'] = 'success' if eligible and all(f.get('source_data_status') == 'success' for f in result['filings']) else 'partial'
            result['status'] = 'checked' if eligible else 'no eligible recent filings'
        except Exception as exc:
            result['error'] = str(exc)[:300]
            result['source_data_status'] = 'blocked' if getattr(exc,'code',None)==403 else 'failed'
    statuses = [r.get('source_data_status') for r in output['results'].values()]
    output['source_data_status'] = 'success' if statuses and all(x=='success' for x in statuses) else 'partial' if any(x in ['success','partial'] for x in statuses) else 'blocked'
    output['elapsed_seconds'] = round(time.monotonic() - started, 3)
    return output
