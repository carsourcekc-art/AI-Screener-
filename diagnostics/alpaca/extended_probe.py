"""Short diagnostic source trials; no production writes or trading endpoints."""
import importlib
import html
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from trial import NY, SYMBOLS, fetch, pct, timestamp, window

OUT = Path('outputs/alpaca-source-probes')
CUTOFF = datetime(2026, 9, 29, 19, 31, 58, tzinfo=NY)
START = CUTOFF.replace(hour=9, minute=30, second=0)
CLOSE = START.replace(hour=16, minute=0)
END = START.replace(hour=20, minute=0)
ISSUERS = {'LTRX': r'Lantronix|\bLTRX\b', 'FEIM': r'Frequency Electronics|\bFEIM\b',
           'SAIC': r'Science Applications|\bSAIC\b', 'APPS': r'Digital Turbine|\bAPPS\b(?=\s*[:)])'}


def get(url, headers=None, params=None):
    request = Request(url + ('?' + urlencode(params) if params else ''),
                      headers=headers or {'User-Agent': 'Mozilla/5.0'})
    with urlopen(request, timeout=10) as response:
        return response.read()


def attempt(fn):
    started = time.monotonic()
    try:
        result = fn()
        return {'status': 'success', 'seconds': round(time.monotonic() - started, 3), 'result': result}
    except HTTPError as error:
        return {'status': 'failed', 'seconds': round(time.monotonic() - started, 3), 'error': 'HTTP ' + str(error.code)}
    except (URLError, TimeoutError):
        return {'status': 'failed', 'seconds': round(time.monotonic() - started, 3), 'error': 'Connection failed or timeout'}
    except Exception as error:
        # Provider response bodies and request credentials are never logged.
        return {'status': 'failed', 'seconds': round(time.monotonic() - started, 3), 'error': type(error).__name__}


def completed_price_asof(bars, cutoff):
    eligible = [bar for bar in bars if timestamp(bar) + timedelta(minutes=1) <= cutoff]
    return max(eligible, key=timestamp) if eligible else None


def return_probe(headers):
    daily = fetch({'symbols': ','.join(SYMBOLS), 'feed': 'sip', 'timeframe': '1Day', 'start': '2025-08-01T00:00:00Z',
                   'end': END.isoformat(), 'adjustment': 'split', 'limit': 10000, 'sort': 'asc'}, headers)
    minute = fetch({'symbols': ','.join(SYMBOLS), 'feed': 'sip', 'timeframe': '1Min', 'start': START.isoformat(),
                    'end': END.isoformat(), 'adjustment': 'raw', 'limit': 10000, 'sort': 'asc'}, headers)
    benchmarks = json.loads((Path(__file__).parent / 'benchmark.json').read_text())
    (OUT / 'fresh_bars.json').write_text(json.dumps({'daily': daily, 'minute': minute}))
    rows = []
    for symbol in SYMBOLS:
        history = sorted(daily[symbol], key=timestamp)
        if len(history) < 253 or timestamp(history[-1]).astimezone(NY).date() != START.date():
            raise ValueError('Insufficient session history')
        official_close = history[-1]['c']
        row = {'ticker': symbol, 'source': 'Alpaca SIP split-adjusted daily bars',
               'official_daily_close': official_close, 'finviz_close': benchmarks[symbol]['Price'],
               'daily_volume': history[-1]['v'], 'finviz_volume': benchmarks[symbol]['Volume'],
               'daily_trade_count': history[-1]['n'], 'finviz_trade_count': benchmarks[symbol]['Trades'],
               'year_252_bars_inclusive': pct(official_close, history[-252]['c']),
               'year_252_intervals': pct(official_close, history[-253]['c']),
               'inclusive_baseline_date': timestamp(history[-252]).astimezone(NY).date().isoformat(),
               'finviz_year': benchmarks[symbol]['Performance (Year)'],
               'year_gap_pp': pct(official_close, history[-252]['c']) - benchmarks[symbol]['Performance (Year)'],
               'finviz_4h': benchmarks[symbol]['Performance (4 Hours)']}
        for name, hour in [('four_elapsed_hours', 12), ('four_hour_bars_inclusive', 13)]:
            boundary = START.replace(hour=hour, minute=0)
            baseline = window(minute[symbol], boundary - timedelta(minutes=1), boundary)
            row[name] = pct(official_close, baseline[-1]['c']) if baseline else None
        base = completed_price_asof(minute[symbol], CUTOFF - timedelta(hours=4))
        final = completed_price_asof(minute[symbol], CUTOFF)
        row['rolling_clock_4h_at_recorded_pm_cutoff'] = pct(final['c'], base['c']) if base and final else None
        row['rolling_clock_baseline_bar'] = base['t'] if base else None
        row['rolling_clock_endpoint_bar'] = final['t'] if final else None
        row['endpoint_price_age_seconds'] = (CUTOFF - timestamp(final) - timedelta(minutes=1)).total_seconds() if final else None
        rows.append(row)
    return {'rows': rows, 'year_definition_status': 'Matches three tickers for one date; inclusive252bars vs anniversary remains ambiguous',
            'four_hour_definition_status': 'Regular-session and rolling-clock hypotheses tested; Finviz exactquote time unverified, sparse endpoint prices flagged',
            'retrieved_at': datetime.now(timezone.utc).isoformat()}


def trade_probe(headers):
    params = {'symbols': ','.join(SYMBOLS), 'start': START.isoformat(), 'end': END.isoformat(),
              'feed': 'sip', 'sort': 'asc', 'limit': 10000}
    trades = {symbol: [] for symbol in SYMBOLS}
    seen = set()
    for _ in range(6):
        payload = json.loads(get('https://data.alpaca.markets/v2/stocks/trades', headers, params))
        for symbol, items in payload['trades'].items():
            if symbol in trades:
                trades[symbol].extend(items)
        token = payload.get('next_page_token')
        if not token:
            break
        if token in seen:
            raise ValueError('Repeated token')
        seen.add(token)
        params['page_token'] = token
    else:
        raise ValueError('Trade pagination exceeds short trial cap')
    (OUT / 'session_trades.json').write_text(json.dumps(trades))
    rows = []
    benchmarks = json.loads((Path(__file__).parent / 'benchmark.json').read_text())
    for symbol, all_items in trades.items():
        items = [item for item in all_items if CLOSE <= timestamp(item) < END]
        regular = [item for item in all_items if START <= timestamp(item) < CLOSE or '6' in item.get('c', [])]
        volume_eligible_regular = [item for item in regular if not set(item.get('c', [])) & {'M', 'Q', '9'}]
        regular_no_odd_lots = [item for item in volume_eligible_regular if 'I' not in item.get('c', [])]
        groups = {}
        for item in items:
            if not (CLOSE <= timestamp(item) < END):
                continue
            conditions = item.get('c', [])
            group = ','.join(conditions)
            bucket = groups.setdefault(group, {'trade_count': 0, 'volume': 0})
            bucket['trade_count'] += 1
            bucket['volume'] += item['s']
        extended = [item for item in items if set(item.get('c', [])) & {'T', 'U'} and not set(item.get('c', [])) & {'6', 'M'}]
        before_cutoff = [item for item in extended if timestamp(item) <= CUTOFF]
        closing = [item for item in items if '6' in item.get('c', []) and 'M' not in item.get('c', [])]
        price_eligible = [item for item in extended if 'T' in item.get('c', []) and not set(item.get('c', [])) & {'I', 'P', 'W', 'U', 'M', 'C', 'H', 'N', 'R', 'V', 'Z', '4', '7'}]
        price_at_cutoff = [item for item in price_eligible if timestamp(item) <= CUTOFF]
        closing_volume = sum(item['s'] for item in closing)
        extended_volume = sum(item['s'] for item in extended)
        rows.append({'ticker': symbol, 'condition_groups': groups,
                     'closing_trade_volume_condition_6': closing_volume,
                     'extended_conditions_T_U_volume_to_20_ET': extended_volume,
                     'closing_plus_extended_volume': closing_volume + extended_volume,
                     'finviz_after_hours_volume': benchmarks[symbol]['After-Hours Volume'],
                     'extended_conditions_T_U_volume_to_run_cutoff': sum(item['s'] for item in before_cutoff),
                     'finviz_trade_count': benchmarks[symbol]['Trades'],
                     'regular_trade_count_volume_eligible': len(volume_eligible_regular),
                     'regular_trade_count_excluding_odd_lots': len(regular_no_odd_lots),
                     'eligible_after_hours_close_at_cutoff': price_at_cutoff[-1]['p'] if price_at_cutoff else None,
                     'finviz_after_hours_close': benchmarks[symbol]['After-Hours Close'],
                     'last_extended_trade_price': extended[-1]['p'] if extended else None,
                     'last_extended_trade_time': extended[-1]['t'] if extended else None,
                     'classification_status': 'Condition-based diagnostic; not proven equivalent to Finviz volume/count definitions'})
    return {'rows': rows, 'source': 'Alpaca historical SIP trades', 'cutoff': CUTOFF.isoformat(),
            'trade_count_note': 'Round-lot/volume-eligible hypotheses recorded separately; no Finviz definition assumed'}


def news_probe(headers):
    payload = json.loads(get('https://data.alpaca.markets/v1beta1/news', headers,
                            {'symbols': ','.join(ISSUERS), 'start': '2026-09-08T00:00:00-04:00',
                             'end': CUTOFF.isoformat(), 'limit': 50, 'sort': 'desc', 'include_content': 'false'}))
    (OUT / 'news_response.json').write_text(json.dumps(payload))
    accepted = {symbol: [] for symbol in ISSUERS}
    rejected = []
    for article in payload.get('news', []):
        published = datetime.fromisoformat(article['created_at'].replace('Z', '+00:00'))
        updated = datetime.fromisoformat(article.get('updated_at', article['created_at']).replace('Z', '+00:00'))
        matched = False
        for symbol, pattern in ISSUERS.items():
            if re.search(pattern, article.get('headline', ''), re.I) and published <= CUTOFF and updated <= CUTOFF and article.get('url') and '/quote/' not in article['url']:
                accepted[symbol].append({key: article.get(key) for key in ('id', 'headline', 'summary', 'url', 'created_at', 'updated_at', 'source', 'symbols')})
                matched = True
        if not matched:
            rejected.append({'headline': article.get('headline'), 'reason': 'No explicit issuer-title match, missing URL, or future revision'})
    feeds = {}
    for symbol, url in [('FEIM', 'https://ir.freqelec.com/rss/news-releases.xml'),
                        ('APPS', 'https://ir.digitalturbine.com/news-events/press-releases/rss')]:
        def rss(url=url):
            raw = get(url)
            root = ET.fromstring(raw)
            rows = []
            for item in root.findall('.//item'):
                date = parsedate_to_datetime(item.findtext('pubDate'))
                if date.tzinfo and date <= CUTOFF and item.findtext('link'):
                    rows.append({'headline': item.findtext('title'), 'url': item.findtext('link'), 'published_at': date.isoformat()})
            return {'source': url, 'items': rows[:3]}
        feeds[symbol] = attempt(rss)
    wires = {}
    for symbol, url in [('SAIC', 'https://www.globenewswire.com/news-release/2026/09/29/3370843/0/en/saic-wins-u-s-customs-and-border-protection-s-742-million-recompete-contract-for-traveler-and-cargo-security-systems.html'),
                        ('LTRX', 'https://www.globenewswire.com/news-release/2026/09/22/3366840/0/en/lantronix-nominates-defense-technology-executive-and-former-navy-seal-jason-lamb-to-board-of-directors.html')]:
        def wire(url=url, symbol=symbol):
            text = get(url).decode('utf-8')
            published = re.search(r'"datePublished"\s*:\s*"([^"]+)"', text)
            headline = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', text)
            if not published or not headline:
                raise ValueError('Missing release metadata')
            date = datetime.fromisoformat(published.group(1).replace('Z', '+00:00'))
            title = html.unescape(headline.group(1))
            if date.tzinfo is None or date > CUTOFF or not re.search(ISSUERS[symbol], title, re.I):
                raise ValueError('Unverified publication time or identity')
            return {'headline': title, 'published_at': date.isoformat(), 'url': url,
                    'coverage': 'Two explicit sample release URLs; discovery is still required for general automation'}
        wires[symbol] = attempt(wire)
    return {'accepted': {key: rows[:3] for key, rows in accepted.items()}, 'rejected': rejected,
            'issuer_feed_backup': feeds, 'issuer_wire_backup': wires, 'has_more_pages': bool(payload.get('next_page_token')),
            'coverage_status': 'Single bounded page; no claim of exhaustive coverage', 'cutoff': CUTOFF.isoformat()}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    headers = {'APCA-API-KEY-ID': os.environ['ALPACA_API_KEY'],
               'APCA-API-SECRET-KEY': os.environ['ALPACA_SECRET_KEY'], 'Accept': 'application/json'}
    report = {'retrieved_at': datetime.now(timezone.utc).isoformat(), 'production_changed': False}
    report['returns'] = attempt(lambda: return_probe(headers))
    report['after_hours_conditions'] = attempt(lambda: trade_probe(headers))
    report['news'] = attempt(lambda: news_probe(headers))
    report['fundamentals'] = attempt(lambda: importlib.import_module('fundamental_probe').run_probe())
    report['estimates'] = attempt(lambda: importlib.import_module('estimate_probe').run_probe(OUT / 'estimates'))
    (OUT / 'probe_report.json').write_text(json.dumps(report, indent=2))
    lines = ['# Short field/source probes', '', 'Production unchanged.', '']
    for name in ('returns', 'after_hours_conditions', 'news', 'fundamentals', 'estimates'):
        lines.append('- ' + name + ': ' + report[name]['status'] + ' (' + str(report[name]['seconds']) + ' seconds)')
    summary = '\n'.join(lines) + '\n'
    print(summary)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as file:
            file.write(summary)


if __name__ == '__main__':
    main()
