"""Four data views, atomic CSV checkpoints and a five sheet Excel workbook."""
import csv
import gzip
import json
from .model import number
from .market_overview import COLUMNS as MARKET_COLUMNS, compact_report
from .diagnostics import FIELD_DEFINITIONS, present, source_issues

from .model import BASE, EXTRAS, FIELDS, FINVIZ, cap_group, convert

META = ['Market Cap Group', 'TradingView Symbol', 'TradingView Observed At', 'Finviz Observed At',
        'Finviz Status', 'Yahoo Observed At', 'Yahoo Status', 'Alpaca Observed At', 'Alpaca Status',
        'Trades Session Date', 'Trades Status', 'Price Session Date', 'Regular Session Close At',
        'Regular Session Close Source', 'Regular Session Close Reference',
        'Performance (4 Hours) Status', 'Performance (4 Hours) Baseline Timestamp',
        'Performance (4 Hours) Endpoint Timestamp', 'After-Hours Status', 'After-Hours Price At',
        'News Observed At', 'News Status', 'Yahoo Source', 'Selection Source', 'TradingView Coverage',
        'Intraday Source', 'Intraday Cutoff At', 'After-Hours Volume Status', 'Trades Definition']
MARKET_REPORT_COLUMNS = MARKET_COLUMNS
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


def readable_settings(status):
    config = status.get('settings', {})
    labels = {
        'cap_0.1to10': ('Market cap', '$100 million to $10 billion'),
        'exch_nasd|nyse': ('Exchanges', 'Nasdaq and NYSE'),
        'geo_usa': ('Country', 'United States'),
        'sh_avgvol_o100': ('Average daily volume', 'Over 100,000 shares'),
        'sh_float_7.5to140x': ('Float', '7.5 million to 140 million shares'),
        'sh_price_o2': ('Share price', 'Over $2'),
        'sh_relvol_0.7to': ('Relative volume', 'At least 0.7'),
        'ta_perf_4wup': ('Monthly performance', 'Positive'),
        'ta_perf2_-5to-1w': ('Weekly performance', 'Minus 5% to minus 1% (requested custom range)'),
    }
    rows = [('Run started', status.get('started_at', 'Unknown')),
            ('Run status', status.get('status', 'Unknown')),
            ('Collection cutoff', status.get('data_cutoff_at', 'Not recorded')),
            ('Target trading session', (status.get('session_context') or {}).get('day', 'Unavailable')),
            ('Session selection', 'Latest observed regular session at or before the delayed data cutoff'),
            ('TradingView discovery limit', config.get('universe_limit', 'Unknown')),
            ('Finviz result limit', config.get('selection_limit') or 'All matching stocks'),
            ('Filter verification', 'Requested filters below; Finviz enforcement is not independently verified')]
    for token in config.get('finviz_filters', '').split(','):
        if token:
            rows.append(labels.get(token, ('Additional Finviz filter', 'Saved provider setting')))
    rows.append(('News headlines', 'Enabled' if config.get('news_enabled') else 'Disabled'))
    for field, definition in {**FIELD_DEFINITIONS, **status.get('field_definitions', {})}.items():
        rows.append((field + ' definition', definition))
    for error in source_issues(status):
        rows.append(('Source issue', error.get('source', 'Unknown') + ': ' + error.get('reason', 'Unavailable')))
    return rows


def value_present(value):
    return present(value)


def save(out, broad, selected, status, final=False):
    out.mkdir(parents=True, exist_ok=True)
    tables = views(broad, selected)
    report_rows = compact_report(status.get('market_report_rows', []), broad)
    tables.append(('market_report', MARKET_REPORT_COLUMNS, report_rows))
    status['counts'] = {name: len(rows) for name, _, rows in tables}
    status['columns'] = {'broad': len(BROAD_COLUMNS), 'finviz': len(SELECTED_COLUMNS)}
    status['finviz_rows_returned'] = sum(row.get('Finviz Status') == 'OK' for row in selected)
    status['field_coverage'] = {key: sum(value_present(row.get(key)) for row in selected) for key in SELECTED_COLUMNS}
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
        from openpyxl.styles import PatternFill, Alignment
        book = Workbook(write_only=True)
        for name, columns, rows in tables:
            sheet = book.create_sheet(name.replace('_', ' ').title())
            sheet.freeze_panes = 'C2'
            if name == 'market_report':
                sheet.freeze_panes = 'B2'
                sheet.sheet_view.showGridLines = False
                for column, width in {'A':28,'B':112,'C':19,'D':25}.items():
                    sheet.column_dimensions[column].width = width
                sheet.sheet_properties.pageSetUpPr.fitToPage = True
                sheet.page_setup.orientation = 'landscape'
                sheet.page_setup.paperSize = '9'  # A4 paper code; supported in write only mode
                sheet.page_setup.fitToWidth = 1
                sheet.page_setup.fitToHeight = 1
                sheet.print_title_rows = '1:1'
                sheet.print_area = f'A1:D{len(rows) + 1}'
            sheet.append(columns)
            for index, row in enumerate(rows, 1):
                if name == 'market_report':
                    sheet.row_dimensions[index + 1].height = 42 if len(str(row.get('Overview', ''))) > 160 else 30
                cells = []
                for key in columns:
                    value = index if key == 'No.' else display(row.get(key))
                    cell = WriteOnlyCell(sheet, value=value)
                    if isinstance(value, str):
                        cell.data_type = 's'
                    if name == 'market_report':
                        cell.alignment = Alignment(vertical='top', wrap_text=True)
                        if key == 'Section':
                            cell.fill = PatternFill('solid', fgColor='E8EEF5')
                        if key == 'Source' and str(row.get('URL', '')).startswith(('https://','http://')):
                            cell.hyperlink = row['URL']
                            cell.style = 'Hyperlink'
                    cells.append(cell)
                sheet.append(cells)
            sheet.auto_filter.ref = f'A1:{__import__("openpyxl").utils.get_column_letter(len(columns))}{len(rows) + 1}'
            if name == 'finviz':
                sheet.append([])
                sheet.append(['Run settings'])
                for label, value in readable_settings(status):
                    cells = [WriteOnlyCell(sheet, value=str(v)) for v in (label, value)]
                    for cell in cells:
                        cell.data_type = 's'
                    sheet.append(cells)
        sheet = book.create_sheet('Coverage and Errors')
        sheet.append(['Field coverage: populated values out of stocks in each tab'])
        sheet.append(['Screener', 'Field', 'Populated', 'Total', 'Missing'])
        for name, columns, rows in tables:
            if name == 'market_report':
                continue
            for key in columns:
                if key == 'No.':
                    count = len(rows)
                else:
                    count = sum(value_present(row.get(key)) for row in rows)
                sheet.append([name.title(), key, count, len(rows), len(rows) - count])
        sheet.append([])
        sheet.append(['Source errors and other issues'])
        issues = source_issues(status)
        if not issues:
            sheet.append(['No source errors recorded. Missing values may still be present.'])
        for issue in issues:
            sheet.append([safe_cell(str(issue.get('source', 'Unknown'))), safe_cell(str(issue.get('reason', issue.get('error', 'Unavailable'))))])
        temp = out / 'screener.tmp.xlsx'
        book.save(temp)
        temp.replace(out / 'screener.xlsx')

