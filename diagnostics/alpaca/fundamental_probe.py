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

def run_probe(cutoff=DEFAULT_CUTOFF, user_agent=None):
    """Return results + raw evidence; <=14 HTTP requests, timeout10s, timebox160s."""
    cutoff_dt = datetime.fromisoformat(cutoff.replace('Z', '+00:00'))
    if cutoff_dt.tzinfo is None: raise ValueError('cutoff must include timezone')
    started = time.monotonic(); last_call = 0.0
    output = {'cutoff': cutoff, 'retrieved_at': datetime.now(timezone.utc).isoformat(),
              'results': {}, 'raw': {}, 'requests': [], 'scope': 'diagnostic only; no float/insider percentage replacement'}
    def fetch(url):
        nonlocal last_call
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
    try:
        mapping = json.loads(fetch('https://www.sec.gov/files/company_tickers.json'))
        ciks = {r['ticker']: int(r['cik_str']) for r in mapping.values()
                if r['ticker'] in ['WTTR', 'CRCT', 'SAIC', 'FEIM', 'LTRX']}
    except Exception as exc:
        output['error'] = 'SEC identity lookup: ' + str(exc)[:300]; return output
    for ticker in ['WTTR', 'CRCT', 'SAIC', 'FEIM', 'LTRX']:
        result = {'ticker': ticker, 'filings': []}; output['results'][ticker] = result
        try:
            cik = ciks[ticker]; result['cik'] = cik
            submissions_url = f'https://data.sec.gov/submissions/CIK{cik:010}.json'
            submissions = json.loads(fetch(submissions_url))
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
                    body = fetch(url)
                    parsed = parse_share_cover(body, ticker) if wanted == '10-Q' else parse_form4(body)
                    if wanted == '10-Q' and parsed.get('shares_asof', '9999') > cutoff_dt.date().isoformat():
                        parsed = {'status': 'rejected future share asof'}
                    if wanted == '4' and parsed.get('issuer_ticker', '').upper() != ticker:
                        parsed = {'status': 'rejected issuer identity mismatch'}
                    evidence['parsed'] = parsed
                except Exception as exc: evidence['error'] = str(exc)[:300]
                result['filings'].append(evidence)
            result['status'] = 'checked' if eligible else 'no eligible recent filings'
        except Exception as exc: result['error'] = str(exc)[:300]
    output['elapsed_seconds'] = round(time.monotonic() - started, 3)
    return output
