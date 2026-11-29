"""No network: representative HTML, fixed daily prices and mocked transport."""
import copy
import csv
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from openpyxl import load_workbook
from streamlined_screener import market_report as m
from streamlined_screener.http import Client
from streamlined_screener.model import CONFIG
from streamlined_screener.output import save

NOW = datetime(2026, 11, 26, 23, tzinfo=timezone.utc)
SECTORS = '<table><thead><td>Name</td><td>Perf Week</td><td>Perf Month</td><td>Change %</td><td>Rel Volume</td></thead><tr><td>Technology</td><td>2%</td><td>5%</td><td>-1%</td><td>1.2</td></tr></table>'
BRIEF = '<nav><p>Navigation must not appear in the report.</p></nav><meta property="article:published_time" content="2026-11-25T14:00:00Z"><h1>Daily market update</h1><h2>Economic events</h2><p>' + 'Inflation and jobs data affected Treasury yields and equity markets. ' * 3 + '</p><h2>Major companies</h2><p>' + 'Major semiconductor company earnings changed expectations for the technology sector. ' * 3 + '</p><h2>Disclosures</h2><p>' + 'Disclosure text. ' * 15 + '</p>'
BREADTH = '<div>Advancing 60.8% (3390) Declining (1943) 34.8% New High 12.2% (97) New Low (695) 87.8% Above 33.9% (1884) SMA50 Below (3677) 66.1% Above 34.4% (1911) SMA200 Below (3650) 65.6%</div>'

def chart():
    days = []; date = NOW - timedelta(days=65)
    while date.date() < NOW.date():
        if date.weekday() < 5: days.append(date.replace(hour=14, minute=30, second=0))
        date += timedelta(days=1)
    return json.dumps({'chart': {'result': [{'timestamp': [int(d.timestamp()) for d in days],
        'indicators': {'quote': [{'close': [100+i for i in range(len(days))], 'volume': [1000] * (len(days)-1) + [2000]}]}}]}})

class MarketReportTests(unittest.TestCase):
    def fixture(self, path, bad_sector=False, stale_daily=False):
        client = Client(Path(path), copy.deepcopy(CONFIG))
        def respond(req, **kwargs):
            url = req.full_url
            if url == m.HOME_URL: text = BREADTH
            elif 'finviz' in url: text = '<html>Unavailable</html>' if bad_sector else SECTORS
            elif 'finance/chart/' in url: text = chart()
            else:
                text = BRIEF
                if stale_daily and 'schwab' in url: text = BRIEF.replace('2026-11-25', '2026-10-01')
            return io.BytesIO(text.encode())
        with patch('urllib.request.urlopen', side_effect=respond) as http:
            rows, errors = m.collect(client, cutoff=NOW)
        self.assertEqual(http.call_count, 3 + len(m.BRIEFINGS) + len(m.ASSETS) + int(stale_daily))
        return rows, errors

    def test_complete_report_uses_only_configured_sources_and_no_bbc(self):
        with tempfile.TemporaryDirectory() as path:
            rows, errors = self.fixture(path)
            self.assertFalse(errors)
            self.assertEqual({r['Period'] for r in rows if r['Category'] == 'Market Briefing'}, {'Daily','Weekly','Monthly'})
            self.assertEqual({r['Period'] for r in rows if r['Category'] == 'Sector Performance'}, {'Daily','Weekly','Monthly'})
            self.assertFalse(any('bbc' in r['URL'] for r in rows))
            self.assertTrue(any(r['Category'] == 'Market Performance' for r in rows))
            self.assertFalse(any(r['Category'] == 'Major Companies' for r in rows))

    def test_source_failure_keeps_independent_sources(self):
        with tempfile.TemporaryDirectory() as path:
            rows, errors = self.fixture(path, bad_sector=True)
            self.assertEqual(len(errors), 2)
            self.assertTrue(any(r['Category'] == 'Market Briefing' and r['Status'] == 'OK' for r in rows))
            self.assertTrue(any(r['Category'] == 'Risk Conditions' and r['Status'] == 'OK' for r in rows))

    def test_stale_daily_attempts_fallback_and_retains_stale_marker(self):
        with tempfile.TemporaryDirectory() as path:
            rows, errors = self.fixture(path, stale_daily=True)
            self.assertTrue(any(r['Source'] == 'Schwab' and r['Status'] == 'STALE' for r in rows))
            self.assertTrue(any(r['Source'] == 'Briefing' and r['Status'] == 'OK' for r in rows))

    def test_sector_numbers_aliases_and_rank(self):
        rows = m.group_rows(SECTORS.replace('Perf Week','Performance (Week)').replace('Perf Month','Performance (Month)'), 'Sector Performance', m.SECTOR_URL, NOW.isoformat())
        self.assertEqual([r['Value'] for r in rows[:3]], [-1,2,5])
        self.assertEqual([r['Rank'] for r in rows[:3]], [1,1,1])

    def test_breadth_counts_are_not_confused_with_percentages(self):
        rows = {r['Item']: r['Value'] for r in m.breadth_rows(BREADTH, NOW.isoformat())}
        self.assertEqual(rows['Stocks advancing'],60.8)
        self.assertEqual(rows['Advancing stock count'],3390)
        self.assertEqual(rows['New yearly lows'],695)
        self.assertEqual(rows['Stocks above 200 day average'],34.4)

    def test_briefing_extracts_body_and_stops_at_disclosures(self):
        rows = m.briefing_rows(BRIEF,'Daily','Schwab','url',NOW.isoformat(),NOW)
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r['Data Date'] == '2026-11-25' for r in rows))
        self.assertNotIn('Disclosure text', str(rows))
        self.assertNotIn('Navigation', str(rows))

    def test_missing_and_partial_dates_never_claim_current_day(self):
        body = BRIEF.replace('2026-11-25T14:00:00Z','')
        self.assertEqual(m.briefing_rows(body,'Weekly','Publisher','url','now',NOW)[0]['Status'],'DATE_UNKNOWN')
        rows = m.briefing_rows(body.replace('<h1>','November 2026<h1>'),'Weekly','Publisher','url','now',NOW)
        self.assertEqual(rows[0]['Data Date'],'2026-11')
        self.assertEqual(rows[0]['Status'],'DATE_PARTIAL')

    def test_daily_history_math_cutoff_volume_and_yield_units(self):
        rows = m.asset_rows(chart(),'Major Companies','NVDA','NVDA','url','now',NOW)
        daily = next(r for r in rows if r['Period']=='Daily')
        self.assertAlmostEqual(daily['Value'],(146/145-1)*100)
        self.assertEqual(daily['Period End'],'2026-11-25')
        self.assertEqual(rows[-1]['Value'],2)
        weekly = next(r for r in rows if r['Period']=='Weekly')
        self.assertAlmostEqual(weekly['Value'],(146/141-1)*100)
        yields = m.asset_rows(chart(),'Risk Conditions','^TNX','10 year','url','now',NOW)
        self.assertEqual(yields[1]['Unit'],'basis points')
        self.assertEqual(yields[1]['Value'],100)
        data=json.loads(chart()); r=data['chart']['result'][0]
        r['timestamp'].append(int(NOW.replace(hour=14,minute=30).timestamp()))
        r['indicators']['quote'][0]['close'].append(200)
        r['indicators']['quote'][0]['volume'].append(3000)
        intraday=m.asset_rows(json.dumps(data),'Major Companies','NVDA','NVDA','url','now',NOW.replace(hour=20))
        self.assertEqual(intraday[0]['Data Date'],'2026-11-25')
        self.assertEqual(intraday[0]['Value'],146)

    def test_sample_breadth_uses_only_available_numbers(self):
        broad = [{'market_cap_basic':100e6,'change':10,'Perf.W':-6,'Perf.1M':None}, {'market_cap_basic':100e6,'change':None,'Perf.W':2}]
        rows=m.small_stock_rows(broad)
        daily=next(r for r in rows if r['Item']=='Micro Median return' and r['Period']=='Daily')
        self.assertEqual(daily['Value'],10)
        self.assertEqual(daily['Sample Size'],1)
        self.assertTrue(any(r['Status']=='NO_DATA' for r in rows))

    def test_workbook_exports_compact_report_and_safe_source(self):
        from streamlined_screener.market_overview import COLUMNS
        with tempfile.TemporaryDirectory() as path:
            out=Path(path)
            rows=[m.row('Market Briefing','Daily','Overview','Stocks rose as investors assessed the latest inflation data and Federal Reserve policy.', '=unsafe()', 'https://example.org/brief', 'now', **{'Data Date':'2026-11-25'})]
            save(out,[],[],{'market_report_rows':rows},final=True)
            book=load_workbook(out/'screener.xlsx',read_only=False)
            sheet=book['Market Report']
            self.assertIn('Coverage and Errors',book.sheetnames)
            self.assertEqual([c.value for c in sheet[1]],COLUMNS)
            self.assertEqual(sheet.max_row,15)
            self.assertEqual(sheet.max_column,4)
            self.assertEqual(sheet['D2'].data_type,'s')
            self.assertEqual(sheet['D2'].hyperlink.target,'https://example.org/brief')
            self.assertEqual(sheet.page_setup.fitToWidth,1)
            self.assertEqual(sheet.page_setup.fitToHeight,1)
            book.close()
            with (out/'market_report.csv').open(encoding='utf-8-sig') as f:
                values=list(csv.DictReader(f));self.assertTrue(values[0]['Source'].startswith("'="))

    def test_futures_cutoff_date_bar_is_excluded(self):
        data=json.loads(chart()); r=data['chart']['result'][0]
        r['timestamp'].append(int(NOW.replace(hour=0,minute=0).timestamp()))
        r['indicators']['quote'][0]['close'].append(999)
        r['indicators']['quote'][0]['volume'].append(3000)
        rows=m.asset_rows(json.dumps(data),'Risk Conditions','CL=F','Oil','url','now',NOW)
        self.assertEqual(rows[0]['Value'],146)

    def test_briefing_backup_timestamp_can_be_flagged_stale(self):
        body=BRIEF.replace('2026-11-25T14:00:00Z','') + '<p>Last Updated: 02-Nov-26 09:07 ET</p>'
        rows=m.briefing_rows(body,'Daily','Briefing','url','now',NOW)
        self.assertEqual(rows[0]['Data Date'],'2026-11-02')
        self.assertEqual(rows[0]['Status'],'STALE')
