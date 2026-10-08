"""Period-aligned SEC candidates; share classes never imply a market-cap basis."""
from datetime import date
from html.parser import HTMLParser
import re
import math


def instant_fact(payload, namespace, tag, unit, cutoff):
    records = payload.get('facts', {}).get(namespace, {}).get(tag, {}).get('units', {}).get(unit, [])
    rows = []
    try:
        asof = date.fromisoformat(str(cutoff))
    except (TypeError, ValueError):
        return None
    for row in records:
        try:
            end = date.fromisoformat(row['end'])
            filed = date.fromisoformat(row['filed'])
        except (KeyError, TypeError, ValueError):
            continue
        if (row.get('start') or row.get('form') not in ('10-Q', '10-K')
                or not row.get('accn') or end > filed or filed > asof):
            continue
        rows.append(row)
    if not rows:
        return None
    latest = max((row['end'], row['filed']) for row in rows)
    selected = [row for row in rows if (row['end'], row['filed']) == latest]
    try:
        values = {(row['accn'], float(row['val'])) for row in selected}
    except (KeyError, TypeError, ValueError):
        return None
    if len(values) != 1 or not math.isfinite(next(iter(values))[1]):
        return None
    return selected[0]



def sec_quick_ratio(payload, cutoff):
    tags = ['AssetsCurrent', 'LiabilitiesCurrent', 'InventoryNet']
    facts = [instant_fact(payload, 'us-gaap', tag, 'USD', cutoff) for tag in tags]
    if not all(facts):
        return {'status': 'MISSING_COMPONENT'}
    if len({(r['end'], r['accn']) for r in facts}) != 1:
        return {'status': 'PERIOD_OR_FILING_MISMATCH'}
    if (date.fromisoformat(cutoff) - date.fromisoformat(facts[0]['end'])).days > 200:
        return {'status': 'STALE_FINANCIAL_PERIOD'}
    assets, liabilities, inventory = [float(row['val']) for row in facts]
    if liabilities <= 0:
        return {'status': 'INVALID_DENOMINATOR'}
    if assets < 0 or inventory < 0 or inventory > assets:
        return {'status': 'INVALID_NUMERATOR'}
    value = (assets - inventory) / liabilities
    if not math.isfinite(value):
        return {'status': 'INVALID_RESULT'}
    return {'status': 'OK', 'value': value,
            'period_end': facts[0]['end'], 'filed': max(r['filed'] for r in facts),
            'components': dict(zip(tags, facts))}


def apply_sec_quick_ratios(frame, client):
    """Use only SEC facts already fetched by the collector; no extra requests."""
    for index, row in frame.iterrows():
        ticker = str(row.get('Ticker') or row.get('Yahoo Ticker')).upper().replace('-', '.')
        evidence = row.get('SEC Quick Ratio Evidence')
        if not isinstance(evidence, dict):
            continue
        candidate = evidence.get('candidate', {})
        # Recheck cached components under current rules; old derived values
        # cannot bypass finite/conflict/as-of validation. No new SEC requests.
        components = candidate.get('components', {})
        if not isinstance(components, dict):
            components = {}
        payload = {'facts': {'us-gaap': {tag: {'units': {'USD': [fact]}}
                   for tag, fact in components.items() if isinstance(fact, dict)}}}
        candidate = sec_quick_ratio(payload, str(client.target))
        valid = candidate.get('status') == 'OK'
        sector = str(row.get('Sector', '')).lower()
        if sector in ('financial', 'financial services', 'real estate'):
            valid = False
        record = client.replace(frame, index, ticker, 'Quick Ratio',
            candidate.get('value') if valid else None,
            {**evidence.get('metadata', {}), 'source': 'SEC period-aligned balance sheet',
             'unit': 'ratio', 'components': candidate.get('components'),
             'candidate_status': candidate.get('status')},
            'current_assets_minus_inventory_over_current_liabilities_v1',
            period_end=candidate.get('period_end'))
        if record['used_candidate']:
            frame.loc[index, 'Quick Ratio Source'] = 'SEC period-aligned balance sheet'
            frame.loc[index, 'Quick Ratio Basis'] = '(AssetsCurrent - InventoryNet) / LiabilitiesCurrent; same SEC period and accession'
            frame.loc[index, 'Quick Ratio Retrieved At'] = evidence.get('metadata', {}).get('fetched_at')
            frame.loc[index, 'Quick Ratio Period End'] = candidate['period_end']
            frame.loc[index, 'Quick Ratio Filed'] = candidate['filed']
    return frame


def sec_long_term_debt_equity(payload, cutoff):
    """Strict noncurrent debt/equity pair; no zero inferred from absent debt."""
    tags = ['LongTermDebtNoncurrent', 'StockholdersEquity']
    facts = [instant_fact(payload, 'us-gaap', tag, 'USD', cutoff) for tag in tags]
    if not all(facts):
        return {'status': 'MISSING_COMPONENT'}
    if len({(row['end'], row['accn']) for row in facts}) != 1:
        return {'status': 'PERIOD_OR_FILING_MISMATCH'}
    if (date.fromisoformat(cutoff) - date.fromisoformat(facts[0]['end'])).days > 200:
        return {'status': 'STALE_FINANCIAL_PERIOD'}
    debt, equity = [float(row['val']) for row in facts]
    if debt < 0 or equity == 0:
        return {'status': 'INVALID_COMPONENT'}
    value = debt / equity
    if not math.isfinite(value):
        return {'status': 'INVALID_RESULT'}
    return {'status': 'OK', 'value': value, 'period_end': facts[0]['end'],
            'filed': max(row['filed'] for row in facts), 'components': dict(zip(tags, facts))}


def apply_sec_long_term_debt_equity(frame, client):
    """Fill missing ratios only, using facts already fetched; retain providers."""
    for index, row in frame.iterrows():
        try:
            if math.isfinite(float(row.get('LT Debt/Equity'))):
                continue
        except (TypeError, ValueError):
            pass
        evidence = row.get('SEC LT Debt/Equity Evidence')
        if not isinstance(evidence, dict):
            continue
        components = evidence.get('candidate', {}).get('components', {})
        if not isinstance(components, dict):
            continue
        payload = {'facts': {'us-gaap': {tag: {'units': {'USD': [fact]}}
                   for tag, fact in components.items() if isinstance(fact, dict)}}}
        candidate = sec_long_term_debt_equity(payload, str(client.target))
        if candidate.get('status') != 'OK':
            continue
        ticker = str(row.get('Ticker') or row.get('Yahoo Ticker')).upper().replace('-', '.')
        meta = evidence.get('metadata', {})
        record = client.replace(frame, index, ticker, 'LT Debt/Equity', candidate['value'],
            {**meta, 'source': 'SEC period-aligned balance sheet', 'unit': 'ratio',
             'components': candidate['components']}, 'noncurrent_debt_over_stockholders_equity_v1',
            period_end=candidate['period_end'])
        if record['used_candidate']:
            frame.loc[index, 'LT Debt/Equity Source'] = 'SEC period-aligned balance sheet'
            frame.loc[index, 'LT Debt/Equity Basis'] = 'LongTermDebtNoncurrent / StockholdersEquity; same SEC period and accession'
            frame.loc[index, 'LT Debt/Equity Period End'] = candidate['period_end']
            frame.loc[index, 'LT Debt/Equity Retrieved At'] = meta.get('fetched_at')
            frame.loc[index, 'LT Debt/Equity Status'] = 'OK_SEC_FALLBACK'
    return frame


class ShareParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.contexts, self.units, self.facts = {}, {}, []
        self.context = self.unit = self.fact = None
        self.capture = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'xbrli:context':
            self.context = {'id': attrs.get('id'), 'members': []}
        elif tag == 'xbrli:unit':
            self.unit = {'id': attrs.get('id')}
        elif self.context is not None and tag in ('xbrli:instant', 'xbrldi:explicitmember'):
            self.capture, self.text = tag, []
            if tag == 'xbrldi:explicitmember':
                self.context['axis'] = attrs.get('dimension')
        elif self.unit is not None and tag == 'xbrli:measure':
            self.capture, self.text = tag, []
        elif tag == 'ix:nonfraction' and attrs.get('name', '').split(':')[-1] == 'EntityCommonStockSharesOutstanding':
            self.fact, self.text = attrs, []

    def handle_data(self, data):
        if self.capture or self.fact is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == self.capture:
            text = ''.join(self.text).strip()
            if tag == 'xbrli:instant':
                self.context['as_of'] = text
            elif tag == 'xbrldi:explicitmember':
                self.context['members'].append({'axis': self.context.pop('axis', None), 'member': text})
            else:
                self.unit['measure'] = text
            self.capture, self.text = None, []
        elif tag == 'xbrli:context' and self.context is not None:
            self.contexts[self.context['id']] = self.context
            self.context = None
        elif tag == 'xbrli:unit' and self.unit is not None:
            self.units[self.unit['id']] = self.unit
            self.unit = None
        elif tag == 'ix:nonfraction' and self.fact is not None:
            self.facts.append({**self.fact, 'text': ''.join(self.text).strip()})
            self.fact, self.text = None, []


def extract_share_classes(html, cutoff):
    parser = ShareParser()
    parser.feed(html)
    rows = []
    for fact in parser.facts:
        context = parser.contexts.get(fact.get('contextref'), {})
        as_of = context.get('as_of')
        measure = parser.units.get(fact.get('unitref'), {}).get('measure', '')
        text = fact['text'].replace(',', '').replace('\xa0', '').strip()
        if not as_of or as_of > cutoff or measure.split(':')[-1] != 'shares':
            continue
        if fact.get('format', '').split(':')[-1] not in ('', 'num-dot-decimal'):
            continue
        if not re.fullmatch(r'\d+(?:\.\d+)?', text):
            continue
        value = float(text) * 10 ** int(fact.get('scale', 0))
        if fact.get('sign') == '-' or value <= 0:
            continue
        rows.append({'shares': value, 'as_of': as_of, 'members': context['members'],
                     'context_id': context['id'], 'tag': fact['name']})
    seen = {}
    for row in rows:
        key = (row['as_of'], tuple((m['axis'], m['member']) for m in row['members']))
        if key in seen and seen[key]['shares'] != row['shares']:
            return {'status': 'CONFLICTING_SHARE_FACTS', 'classes': []}
        seen[key] = row
    if not seen:
        return {'status': 'NO_USABLE_CLASS_FACTS', 'classes': []}
    newest = max(row['as_of'] for row in seen.values())
    selected = [row for row in seen.values() if row['as_of'] == newest]
    return {'status': 'EXTRACTED_ECONOMIC_BASIS_UNVERIFIED', 'classes': selected}
