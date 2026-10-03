"""Period-aligned SEC candidates; share classes never imply a market-cap basis."""
from datetime import date
from html.parser import HTMLParser
import re


def instant_fact(payload, namespace, tag, unit, cutoff):
    records = payload.get('facts', {}).get(namespace, {}).get(tag, {}).get('units', {}).get(unit, [])
    rows = [r for r in records if not r.get('start') and r.get('end') and r.get('filed')
            and r.get('form') in ('10-Q', '10-K') and r['filed'] <= cutoff
            and r['end'] <= cutoff]
    return max(rows, key=lambda r: (r['end'], r['filed'])) if rows else None


def sec_quick_ratio(payload, cutoff):
    tags = ['AssetsCurrent', 'LiabilitiesCurrent', 'InventoryNet']
    facts = [instant_fact(payload, 'us-gaap', tag, 'USD', cutoff) for tag in tags]
    if not all(facts):
        return {'status': 'MISSING_COMPONENT'}
    if len({(r['end'], r['accn']) for r in facts}) != 1:
        return {'status': 'PERIOD_OR_FILING_MISMATCH'}
    if (date.fromisoformat(cutoff) - date.fromisoformat(facts[0]['end'])).days > 200:
        return {'status': 'STALE_FINANCIAL_PERIOD'}
    if facts[1]['val'] <= 0:
        return {'status': 'INVALID_DENOMINATOR'}
    return {'status': 'OK', 'value': (facts[0]['val'] - facts[2]['val']) / facts[1]['val'],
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
            frame.loc[index, 'Quick Ratio Period End'] = candidate['period_end']
            frame.loc[index, 'Quick Ratio Filed'] = candidate['filed']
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
