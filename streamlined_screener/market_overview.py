"""A bounded reading view of market evidence. No AI or generated news claims."""
import re
from .market_report import number, small_stock_rows

COLUMNS = ['Section', 'Overview', 'As Of', 'Source']
MAX_ROWS = 14
MAX_WORDS = 500


def clipped(text, limit=45):
    words = str(text or '').split()
    if limit <= 0: return ''
    return ' '.join(words[:max(0, limit - 1)] + ['…']) if len(words) > limit else ' '.join(words)


def compact_report(evidence, broad=()):
    """Always produce the same small set of sections, including honest gaps."""
    evidence = list(evidence or [])
    result = []
    used = set()

    def add(section, text, refs=(), status='OK'):
        refs = list(refs)
        dates = sorted({str(r.get('Data Date') or r.get('Observed At', '')[:10]) for r in refs if r.get('Data Date') or r.get('Observed At')})
        sources = list(dict.fromkeys(r.get('Source', '') for r in refs if r.get('Source')))
        result.append({'Section': section, 'Overview': clipped(text, 35),
            'As Of': dates[0] if len(dates) == 1 else 'Mixed dates' if dates else 'Not available',
            'Source': ', '.join(sources[:2]), 'URL': refs[0].get('URL', '') if refs else '', 'Status': status})

    def valid(category, period=None):
        return [r for r in evidence if r.get('Category') == category and (not period or r.get('Period') == period)
                and r.get('Status') == 'OK']

    daily = valid('Market Briefing', 'Daily')
    if daily:
        # Prefer one current publisher to avoid conflicting/repeated recaps.
        source = daily[0].get('Source')
        daily = [r for r in daily if r.get('Source') == source]

    def sentences(items):
        out, seen = [], set()
        for item in items:
            for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z(0-9])', str(item.get('Value') or '')):
                sentence = sentence.strip()
                if len(sentence) < 45 or re.search(r"editor.s note|subscribe|tune in|disclosure|past performance|for illustrative|informational purposes", sentence, re.I):
                    continue
                key = re.sub(r'\W', '', sentence.lower())
                if key not in seen:
                    seen.add(key); out.append((sentence, item))
        return out

    candidates = sentences(daily)
    def commentary(section, terms=None, items=None, limit=1, prefer_heading=None):
        pool = sentences(items) if items is not None else candidates
        if prefer_heading:
            pool = sorted(pool, key=lambda s: not bool(re.search(prefer_heading, s[1].get('Item', ''), re.I)))
        chosen, refs = [], []
        for sentence, ref in pool:
            key = re.sub(r'\W', '', sentence.lower())
            if key in used or (terms and not re.search(terms, sentence, re.I)): continue
            chosen.append(sentence); refs.append(ref); used.add(key)
            if len(chosen) == limit: break
        if chosen:
            add(section, ' '.join(chosen), refs)
        else:
            # Absence from the brief is not proof that no relevant event happened.
            add(section, 'No current coverage found in the collected market briefings.', status='NO_CURRENT_COVERAGE')

    commentary('Market mood', prefer_heading=r'^Overview$|market|sentiment')
    # Pick company news before broad macro topics so named catalysts remain visible.
    commentary('Major company news', r'\b(Nvidia|NVDA|Microsoft|MSFT|Apple|AAPL|Amazon|AMZN|Alphabet|Google|Meta|Tesla|Broadcom|AMD|Micron|Oracle|CoreWeave|earnings|guidance|CEO|chief executive)\b', prefer_heading=r'on the move|company|earnings')
    commentary('Economic news', r'\b(inflation|jobs|payroll|employment|rates?|Federal Reserve|Fed|GDP|PCE|CPI)\b')
    commentary('Global and policy news', r'\b(tariffs?|government|policy|war|conflict|sanctions?|Iran|China|Ukraine|Middle East|OPEC|oil supply)\b')
    commentary('Next things to watch', r'\b(next|upcoming|ahead|tomorrow|due|scheduled|calendar|will feature|on the docket)\b', prefer_heading=r'watch|ahead|upcoming')

    def ranking(category, section, positive):
        rows = [r for r in valid(category, 'Daily') if number(r.get('Value')) is not None]
        rows = sorted(rows, key=lambda r: number(r['Value']), reverse=positive)
        rows = [r for r in rows if (number(r['Value']) > 0 if positive else number(r['Value']) < 0)][:3]
        week = {r['Item']: r for r in valid(category, 'Weekly')}
        if not rows:
            add(section, 'No qualifying groups in available data.', status='NO_DATA'); return
        parts = []
        refs = list(rows)
        for r in rows:
            text = f"{r['Item']} {number(r['Value']):+.2f}%"
            w = week.get(r['Item'])
            if w and number(w.get('Value')) is not None:
                text += f" (week {number(w['Value']):+.2f}%)"; refs.append(w)
            parts.append(text)
        add(section, '; '.join(parts) + '. Price performance, not measured fund flows.', refs)

    ranking('Sector Performance', 'Leading sectors', True)
    ranking('Sector Performance', 'Weakest sectors', False)
    ranking('Industry Performance', 'Leading industries', True)
    ranking('Industry Performance', 'Weakest industries', False)

    changes = valid('Market Performance', 'Daily')
    names = {'Nasdaq 100 proxy change': 'QQQ', 'S&P 500 proxy change': 'SPY', 'Russell 2000 proxy change': 'IWM'}
    parts, refs = [], []
    for name, label in names.items():
        r = next((r for r in changes if r.get('Item') == name and number(r.get('Value')) is not None), None)
        if r:
            parts.append(f"{label} {number(r['Value']):+.2f}%"); refs.append(r)
    breadth = valid('Market Participation')
    advancing = next((r for r in breadth if r.get('Item') == 'Stocks advancing' and number(r.get('Value')) is not None), None)
    if advancing:
        parts.append(f"{number(advancing['Value']):.1f}% of stocks advancing"); refs.append(advancing)
    add('Market pulse', '; '.join(parts) + '. Latest completed session changes; breadth is a captured snapshot.' if parts else 'Market figures unavailable.', refs, 'OK' if parts else 'NO_DATA')

    risks = valid('Risk Conditions', 'Snapshot')
    parts, refs = [], []
    for name, label, suffix in [('Volatility index level', 'VIX', ''), ('10 year Treasury yield level', '10 year yield', '%'), ('WTI oil futures level', 'Oil', '')]:
        r = next((r for r in risks if r.get('Item') == name and number(r.get('Value')) is not None), None)
        if r:
            parts.append(f"{label} {number(r['Value']):.2f}{suffix}"); refs.append(r)
    add('Risk check', '; '.join(parts) if parts else 'Risk measures unavailable.', refs, 'OK' if parts else 'NO_DATA')

    sample = small_stock_rows(list(broad))
    parts, refs = [], []
    for group in ('Micro', 'Small', 'Mid'):
        r = next((r for r in sample if r.get('Item') == group + ' Median return' and r.get('Period') == 'Daily' and r.get('Status') == 'OK'), None)
        if r:
            parts.append(f"{group} median {r['Value']:+.2f}% (n={r['Sample Size']})"); refs.append(r)
    add('Small stock conditions', '; '.join(parts) + '. Collected sample only.' if parts else 'No sample statistics available.', refs, 'OK' if parts else 'NO_DATA')

    for period in ('Weekly', 'Monthly'):
        commentary(period + ' context', items=valid('Market Briefing', period), limit=1)

    # A strict display budget remains in force even if upstream pages grow.
    remaining = MAX_WORDS
    for r in result[:MAX_ROWS]:
        r['Overview'] = clipped(r['Overview'], max(0, min(35, remaining)))
        remaining -= len(r['Overview'].split())
    return result[:MAX_ROWS]
