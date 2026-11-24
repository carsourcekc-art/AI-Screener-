"""Four data views, atomic CSV checkpoints and a four sheet Excel workbook."""
import csv
import gzip
import json
from .model import number

from .model import BASE, EXTRAS, FIELDS, FINVIZ, cap_group, convert

META = ['Market Cap Group', 'TradingView Symbol', 'TradingView Observed At', 'Finviz Observed At',
        'Finviz Status', 'Yahoo Observed At', 'Yahoo Status', 'Alpaca Observed At', 'Alpaca Status',
        'Trades Session Date', 'Trades Status', 'Price Session Date', 'Regular Session Close At',
        'Performance (4 Hours) Status', 'Performance (4 Hours) Baseline Timestamp',
        'Performance (4 Hours) Endpoint Timestamp', 'After-Hours Status', 'After-Hours Price At',
        'News Observed At', 'News Status', 'Yahoo Source', 'Selection Source', 'TradingView Coverage',
        'Intraday Source', 'Intraday Cutoff At', 'After-Hours Volume Status', 'Trades Definition']
MARKET_REPORT_COLUMNS = ['Category', 'Period', 'Item', 'Value', 'Source', 'URL', 'Observed At', 'Status']
NEWS = ['News Time', 'News Title', 'News URL'] + [f'News Week {week} Item {i} {part}'
        for week in range(1, 5) for i in (1, 2) for part in ('Title', 'URL', 'Date')]
BROAD_COLUMNS = ['No.'] + [f['name'] for f in FIELDS] + ['TradingView Symbol', 'Market Cap Group', 'TradingView Observed At', 'Universe Inclusion']
SELECTED_COLUMNS = list(dict.fromkeys(BASE + list(FINVIZ.values()) + ['TV.' + f['name'] for f in EXTRAS] + NEWS + META))


def atomic_json(path, data, compressed=False):
    temp = path.with_suffix(path.suffix + '.tmp')
    opener = gzip.open if compressed else open
    with opener(temp, 'wt', encoding='utf-8') as handle:
        json.dump(data, handle, ensure_ascii=False, allow_nan=False, indent=None if compressed else 2)
    temp.replace(path)


def views(broad, selected):
    groups = {name: [] for name in ('micro', 'small', 'mid')}
    for raw in broad:
        name = cap_group(raw.get('market_cap_basic'))
        if name is None:
            continue
        groups[name].append({**{f['name']: convert(raw, f) for f in FIELDS},
            'TradingView Symbol': raw['_symbol'], 'Market Cap Group': name,
            'TradingView Observed At': raw['_observed_at'], 'Universe Inclusion': raw.get('_inclusion', 'TradingView discovery')})
    return [(name, BROAD_COLUMNS, groups[name]) for name in groups] + [('finviz', SELECTED_COLUMNS, selected)]


def display(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    return 'NA' if value is None else value


def safe_cell(value):
    # Prevent scraped names and headlines from becoming spreadsheet formulas.
    if isinstance(value, str) and value[:1] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + value
    return value


def comparison(broad, selected):
    """Same run diagnostics; numeric disagreement alone cannot establish a cause."""
    by_ticker = {r['name']: r for r in broad}
    result = []
    for spec in FIELDS:
        name = spec['name']
        if name not in FINVIZ.values() or name in ('Ticker', 'Company', 'Country', 'Exchange'):
            continue
        pairs = []
        for row in selected:
            raw = by_ticker.get(row['Ticker'])
            if not raw:
                continue
            fv, tv = row.get(name), convert(raw, spec)
            a, b = number(fv), number(tv)
            if a is not None and b is not None:
                pairs.append({'ticker': row['Ticker'], 'finviz': a, 'tradingview': b, 'difference': b - a,
                              'finviz_observed_at': row.get('Finviz Observed At'),
                              'tradingview_observed_at': raw['_observed_at']})
        if pairs:
            result.append({'field': name, 'notes': spec['notes'], 'pairs': pairs})
    return {'causality': 'Not established. Check periods, methodology, units, source timestamps and provider definitions. Different values do not prove a different data supplier.', 'fields': result}


def save(out, broad, selected, status, final=False):
    out.mkdir(parents=True, exist_ok=True)
    tables = views(broad, selected)
    report_rows = status.get('market_report_rows', [])
    if report_rows:
        tables.append(('market_report', MARKET_REPORT_COLUMNS, report_rows))
    status['counts'] = {name: len(rows) for name, _, rows in tables}
    status['columns'] = {'broad': len(BROAD_COLUMNS), 'finviz': len(SELECTED_COLUMNS)}
    status['finviz_rows_returned'] = sum(row.get('Finviz Status') == 'OK' for row in selected)
    status['field_coverage'] = {key: sum(row.get(key) is not None for row in selected) for key in SELECTED_COLUMNS}
    # Each file replacement is atomic; state.json.gz is the authoritative whole checkpoint.
    atomic_json(out / 'state.json.gz', {'broad': broad, 'selected': selected, 'status': status}, compressed=True)
    for name, columns, rows in tables:
        path = out / (name + '.csv')
        temp = path.with_suffix('.csv.tmp')
        with temp.open('w', newline='', encoding='utf-8-sig') as handle:
            writer = csv.writer(handle)
            writer.writerow(columns)
            for index, row in enumerate(rows, 1):
                writer.writerow([index if key == 'No.' else safe_cell(display(row.get(key))) for key in columns])
        temp.replace(path)
    atomic_json(out / 'status.json', status)
    if final:
        atomic_json(out / 'comparison.json.gz', comparison(broad, selected), compressed=True)
        from openpyxl import Workbook
        from openpyxl.cell import WriteOnlyCell
        book = Workbook(write_only=True)
        for name, columns, rows in tables:
            sheet = book.create_sheet(name.title())
            sheet.freeze_panes = 'C2'
            sheet.append(columns)
            for index, row in enumerate(rows, 1):
                cells = []
                for key in columns:
                    value = index if key == 'No.' else display(row.get(key))
                    cell = WriteOnlyCell(sheet, value=value)
                    if isinstance(value, str):
                        cell.data_type = 's'
                    cells.append(cell)
                sheet.append(cells)
            sheet.auto_filter.ref = f'A1:{__import__("openpyxl").utils.get_column_letter(len(columns))}{len(rows) + 1}'
        temp = out / 'screener.tmp.xlsx'
        book.save(temp)
        temp.replace(out / 'screener.xlsx')
