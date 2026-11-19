"""CSV units match the supplied Finviz export: millions, thousands and percent points."""
import json
import math
from pathlib import Path

BASE_COLUMNS = json.loads(Path(__file__).with_name('base_columns.json').read_text())
FINVIZ_FIELDS = {
    'ticker': 'Ticker', 'company': 'Company', 'sector': 'Sector', 'industry': 'Industry',
    'country': 'Country', 'exchange': 'Exchange', 'securityType': 'Security Type',
    'marketCap': 'Market Cap', 'eps': 'EPS (ttm)', 'estQ1': 'EPS Next Q',
    'epsYoY': 'EPS Growth This Year', 'salesQoQ': 'Sales Growth Quarter Over Quarter',
    'epsQoQ': 'EPS Growth Quarter Over Quarter', 'sales': 'Sales',
    'epsSurprise': 'EPS Surprise', 'revenueSurprise': 'Revenue Surprise',
    'evEbitda': 'EV/EBITDA', 'sharesFloat': 'Shares Float',
    'floatoutstandingpct': 'Float %', 'insiderOwn': 'Insider Ownership',
    'insiderTrans': 'Insider Transactions', 'instOwn': 'Institutional Ownership',
    'instTrans': 'Institutional Transactions', 'shortInterestShare': 'Short Float',
    'shortInterestRatio': 'Short Ratio', 'shortInterest': 'Short Interest',
    'curRatio': 'Current Ratio', 'quickRatio': 'Quick Ratio', 'ltdebtEq': 'LT Debt/Equity',
    'debtEq': 'Total Debt/Equity', 'grossMargin': 'Gross Margin',
    'operMargin': 'Operating Margin', 'netMargin': 'Profit Margin',
    'perf4h': 'Performance (4 Hours)', 'perf1w': 'Performance (Week)',
    'perf4w': 'Performance (Month)', 'perf13w': 'Performance (Quarter)',
    'perf26w': 'Performance (Half Year)', 'perfYtd': 'Performance (YTD)',
    'perf52w': 'Performance (Year)', 'beta': 'Beta', 'averageTrueRange': 'Average True Range',
    'volatility1w': 'Volatility (Week)', 'volatility4w': 'Volatility (Month)',
    'sma20': '20-Day Simple Moving Average', 'sma50': '50-Day Simple Moving Average',
    'sma200': '200-Day Simple Moving Average', 'high50d': '50-Day High',
    'low50d': '50-Day Low', 'high52w': '52-Week High', 'low52w': '52-Week Low',
    'highAt': 'All-Time High', 'lowAt': 'All-Time Low', 'rsi': 'Relative Strength Index (14)',
    'earningsDate': 'Earnings Date', 'changeopen': 'Change from Open', 'gap': 'Gap',
    'recom': 'Analyst Recom', 'averageVolume': 'Average Volume',
    'relativeVolume': 'Relative Volume', 'volume': 'Volume', 'trades': 'Trades',
    'prevClose': 'Prev Close', 'open': 'Open', 'high': 'High', 'low': 'Low',
    'price': 'Price', 'change': 'Change', 'afterHoursClose': 'After-Hours Close',
    'afterHoursChange': 'After-Hours Change', 'afterHoursVolume': 'After-Hours Volume',
    'sharesOutstanding2': 'Shares Outstanding', 'PE': 'P/E', 'forwardPE': 'Forward P/E',
    'PEG': 'PEG', 'PS': 'P/S', 'PB': 'P/B', 'PC': 'Price/Cash', 'PFCF': 'Price/FCF',
    'evSales': 'EV/Sales', 'enterpriseValue': 'Enterprise Value',
    'epsYoY1': 'EPS Growth Next Year', 'eps3Years': 'EPS Growth Past 3 Years',
    'eps5Years': 'EPS Growth Past 5 Years', 'estLTGrowth': 'EPS Growth Next 5 Years',
    'sales3Years': 'Sales Growth Past 3 Years', 'sales5Years': 'Sales Growth Past 5 Years',
    'epsYoYTTM': 'EPS Growth TTM', 'salesYoYTTM': 'Sales Growth TTM',
    'roa': 'Return on Assets', 'roe': 'Return on Equity', 'roi': 'Return on Invested Capital',
    'dividendYield': 'Dividend Yield', 'dividendTTM': 'Dividend TTM',
    'dividendExDate': 'Dividend Ex Date', 'dividend3y': 'Dividend Growth 3 Years',
    'dividend5y': 'Dividend Growth 5 Years', 'payoutRatio': 'Dividend Payout',
    'perf3y': 'Performance (3 Years)', 'perf5y': 'Performance (5 Years)',
    'targetPrice': 'Target Price', 'ipoDate': 'IPO Date', 'cashPerShare': 'Cash per Share',
    'averageUsdVolume': 'Average Dollar Volume', 'dilutionRisk': 'Dilution Risk Score',
}
DILUTION_FIELDS = [
    'Dilution Risk', 'Dilution Risk Score', 'Dilution Data As Of', 'Dilution Generated At',
    'Dilution Source URL', 'Baby Shelf Restricted', 'Reported Cash', 'Cash Period End',
    'Estimated Current Cash', 'Cash Runway Months', 'Quarterly Operating Cash Flow',
    'Capital Raised Since Cash Report', 'Shelf Count', 'Shelf Capacity',
    'Shelf Raisable Amount', 'Shelf Status', 'Shelf Latest Update', 'Shelf Effective Date', 'Shelf Expiration Date',
    'ATM Count', 'ATM Remaining Capacity', 'ATM Sales Total', 'ATM Latest Update',
    'Equity Line Count', 'Equity Line Remaining Capacity', 'Warrant Count',
    'Warrants Outstanding', 'Warrant Latest Update', 'Convertible Count', 'Offering Count', 'Offering Status',
    'Offering Latest Update', 'Offering Filing Date', 'Offering Final Deal Size', 'Offering Shares Offered',
    'Actual Shares Issued',
    'Offering/Dilution News Flag', 'Financing News Matches JSON',
    'Shares Outstanding Change 3 Months', 'Shares Outstanding Change 6 Months',
    'Shares Outstanding Change 12 Months', 'Share History Basis',
    'Financing Events JSON', 'Share History JSON',
]
META_FIELDS = ['Snapshot At', 'Run ID', 'Market Cap Group', 'Selected', 'Filter Exclusions',
               'Collection Status', 'News Status', 'News Weeks Covered', 'Dilution Status',
               'Field Sources JSON', 'Missing Fields', 'Optional Gaps']


def news_columns():
    return [f'News {w}w {i} {part}' for w in range(1, 5) for i in range(1, 3)
            for part in ('Title', 'URL', 'Published At')]


DATA_FIELDS = list(dict.fromkeys(BASE_COLUMNS + list(FINVIZ_FIELDS.values()) + DILUTION_FIELDS))
COLUMNS = list(dict.fromkeys(DATA_FIELDS + news_columns() + META_FIELDS))


def missing(value):
    return value is None or (isinstance(value, str) and value.strip().lower() in
                             ('', '-', '--', 'na', 'n/a', 'null', 'none', 'nan')) or (
        isinstance(value, float) and not math.isfinite(value))


def number(value):
    if missing(value) or isinstance(value, bool):
        return None
    try:
        if isinstance(value, str):
            value = value.strip().replace(',', '').replace('%', '').replace('$', '')
            suffix = value[-1:].upper()
            if suffix in {'K', 'M', 'B', 'T'}:
                return float(value[:-1]) * {'K': 1e3, 'M': 1e6, 'B': 1e9, 'T': 1e12}[suffix]
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def merge_missing(row, values, source, observed_at):
    sources = row.setdefault('_sources', {})
    for key, value in values.items():
        if not key.startswith('_') and not missing(value) and missing(row.get(key)):
            row[key] = value
            sources[key] = {'source': source, 'observed_at': observed_at}


def group_for(row, groups):
    cap = number(row.get('Market Cap'))
    if cap is None:
        return 'unknown'
    cap *= 1e6
    for name, (low, high) in groups.items():
        if low <= cap < high or (cap == high and high == max(g[1] for g in groups.values())):
            return name
    return 'other'


def filter_reasons(row, profile):
    reasons = []
    # Reused current profile semantics: strict price/volume/performance minima,
    # inclusive cap/float/RVOL, optional missing float. Never relax to fill 500.
    checks = [('min_market_cap', 'Market Cap', 1e6, 'ge'),
              ('max_market_cap', 'Market Cap', 1e6, 'le'),
              ('min_price', 'Price', 1, 'gt'),
              ('min_average_volume', 'Average Volume', 1e3, 'gt'),
              ('min_relative_volume', 'Relative Volume', 1, 'ge'),
              ('min_week_performance_pct', 'Performance (Week)', 1, 'gt'),
              ('max_week_performance_pct', 'Performance (Week)', 1, 'le'),
              ('min_month_performance_pct', 'Performance (Month)', 1, 'gt')]
    for setting, column, scale, op in checks:
        cutoff = profile.get(setting)
        if cutoff is None:
            continue
        val = number(row.get(column))
        if val is None or not {'ge': lambda: val * scale >= cutoff,
                               'le': lambda: val * scale <= cutoff,
                               'gt': lambda: val * scale > cutoff}[op]():
            reasons.append(setting)
    val = number(row.get('Shares Float'))
    if val is None:
        if not profile.get('allow_missing_float', True):
            reasons.append('missing_float')
    elif ((profile.get('min_float') is not None and val * 1e6 < profile['min_float']) or
          (profile.get('max_float') is not None and val * 1e6 > profile['max_float'])):
        reasons.append('float')
    if row.get('Country') not in ('USA', 'US', 'United States'):
        reasons.append('country')
    if row.get('Exchange') not in ('NASD', 'NASDAQ', 'NYSE', 'NMS', 'NGM', 'NCM', 'NYQ'):
        reasons.append('exchange')
    if row.get('Security Type', '').lower() in ('shell companies', 'etf', 'fund', 'preferred'):
        reasons.append('security_type')
    return reasons


def selected_rows(rows, profile, limit):
    eligible = [r for r in rows if not filter_reasons(r, profile)]
    return sorted(eligible, key=lambda r: (number(r.get('Performance (Week)')) or 0,
                  -(number(r.get('Relative Volume')) or 0), r['Ticker']))[:limit]
