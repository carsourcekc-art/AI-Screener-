"""Bounded, offline regressions of actual collector functions and sourced samples.

Run: python -m unittest discover -s tests -p 'test_collector_fields.py'
No collector module execution, network, screener, or backtest occurs.
"""
import ast
import copy
import datetime as dt
import json
import pathlib
import re
import types
import textwrap
import unittest
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / 'tests/fixtures/collector_field_samples.json').read_text())
ET = ZoneInfo('America/New_York')
CUTOFF = dt.datetime.fromisoformat(SAMPLE['capture_cutoff'])
NAMES = {
    'safe_number', 'safe_percent', 'first_value', 'output_symbol',
    'pct_change_from_latest', 'distance_percent', 'wilder_rsi', 'wilder_atr',
    'consecutive_days', 'technical_snapshot', 'fetch_company_bundle',
    'fetch_selected_enrichment', 'first_valid', 'first_payload_row',
    'normalize_date_string', 'normalize_timestamp', 'migrate_yahoo_label_cache',
    'migrate_primary_debt_equity_cache_record',
    'migrate_selected_debt_equity_cache_record', 'verified_yahoo_extended_volume',
    '_sec_fact_date', '_sec_period_days', 'sec_ttm_sales',
    'news_company_alias', 'parse_news_items', 'fetch_recent_news', 'contains_any',
    'five_year_extremes',
    'five_year_history_request', 'five_year_cache_for_date',
}


def functions():
    tree = ast.parse((ROOT / 'collectors/smcolab_extended.py').read_text())
    ns = dict(pd=pd, np=np, re=re, datetime=dt.datetime, dtime=dt.time,
              _sec_dt=dt, ET=ET, TARGET_DATE=pd.Timestamp(SAMPLE['asof']),
              TARGET_DATE_STR=SAMPLE['asof'], NOW_ET=CUTOFF,
              FMP_API_KEY='', ADD_NEWS_AND_CATALYSTS=True,
              NEWS_LOOKBACK_DAYS=30, MAX_NEWS_HEADLINES=3)
    words = {'OFFERING_WORDS','FDA_WORDS','EARNINGS_WORDS','MA_WORDS',
             'CONTRACT_WORDS','ANALYST_WORDS'}
    body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
    body += [n for n in tree.body if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id in words for t in n.targets)]
    exec(compile(ast.Module(body=body, type_ignores=[]), '<actual collector functions>', 'exec'), ns)
    for name in ['latest_earnings_surprise','earnings_estimates','analyst_actions','yahoo_earnings_retry']:
        ns[name] = lambda ticker: {}
    ns['next_earnings_date'] = lambda info,ticker: (np.nan,np.nan)
    return ns


def mock_info(ns, info):
    ns['yf'] = types.SimpleNamespace(Ticker=lambda symbol: types.SimpleNamespace(get_info=lambda:info))


class CollectorFields(unittest.TestCase):
    def test_drawdowns_use_adjusted_history_before_invalid_ohlc_rows_are_dropped(self):
        import pandas_market_calendars as mcal
        ns = functions()
        target = ns['TARGET_DATE']
        sessions = mcal.get_calendar('NYSE').schedule(
            start_date=(target-pd.Timedelta(days=400)).date(),
            end_date=target.date()).index
        ns['DRAWDOWN_SESSIONS'] = sessions
        dates = sessions[-127:]
        adjusted = np.full(127, 100.)
        adjusted[-5] = 80.
        frame = pd.DataFrame({'Open':100., 'High':101., 'Low':99.,
                              'Close':100., 'Adj Close':adjusted, 'Volume':10000.}, index=dates)
        # The adjusted close is the research input even when raw Close is flat.
        frame.loc[dates[-5], 'Open'] = np.nan
        result = ns['technical_snapshot'](frame, 'EXAMPLE')
        for days in (20, 63, 126):
            self.assertAlmostEqual(result[f'Maximum Drawdown ({days}D)'], -20.)
        frame.loc[dates[-5], 'Adj Close'] = np.nan
        result = ns['technical_snapshot'](frame, 'EXAMPLE')
        self.assertTrue(pd.isna(result['Maximum Drawdown (20D)']))

    def test_average_dollar_volume_uses_daily_products_and_atr_percent(self):
        ns = functions()
        close = np.arange(1., 33.)
        volume = np.arange(100., 132.)
        frame = pd.DataFrame({'Open':close, 'High':close+1, 'Low':close-.5,
                              'Close':close, 'Volume':volume},
                             index=pd.bdate_range(end=ns['TARGET_DATE'], periods=32))
        result = ns['technical_snapshot'](frame, 'EXAMPLE')
        expected = np.mean(close[-20:] * volume[-20:])
        self.assertAlmostEqual(result['Average Dollar Volume (20D)'], expected)
        self.assertNotAlmostEqual(expected, np.mean(close[-20:])*np.mean(volume[-20:]))
        self.assertAlmostEqual(result['ATR %'], result['Average True Range']/32*100)
        # Unknown, negative, or nonfinite volume must not imply zero liquidity.
        for bad in [np.nan, -1, np.inf]:
            with self.subTest(volume=bad):
                invalid = frame.copy()
                invalid.iloc[-5, invalid.columns.get_loc('Volume')] = bad
                self.assertTrue(pd.isna(ns['technical_snapshot'](invalid, 'EXAMPLE')['Average Dollar Volume (20D)']))
        invalid = frame.copy()
        invalid.iloc[-5, invalid.columns.get_loc('Close')] = np.nan
        self.assertTrue(pd.isna(ns['technical_snapshot'](invalid, 'EXAMPLE')['Average Dollar Volume (20D)']))
        invalid = frame.copy()
        invalid.iloc[-1, invalid.columns.get_loc('Close')] = 0
        self.assertTrue(pd.isna(ns['technical_snapshot'](invalid, 'EXAMPLE')['ATR %']))

    def test_three_sourced_ytd_values_and_missing_prior_year(self):
        ns = functions()
        for sample in SAMPLE['prices']:
            with self.subTest(ticker=sample['ticker']):
                index = pd.to_datetime(sample['timestamp'], unit='s', utc=True).tz_convert(ET)
                frame = pd.DataFrame({k.title():v for k,v in sample['bars'].items()}, index=index)
                actual = ns['technical_snapshot'](frame,sample['ticker'])['Performance (YTD)']
                self.assertEqual(round(actual,2),sample['finviz_ytd'])
                current = frame[frame.index.year == 2026]
                self.assertAlmostEqual((current['Close'].iloc[-1]/current['Close'].iloc[0]-1)*100,sample['old_ytd'])
                self.assertTrue(pd.isna(ns['technical_snapshot'](current,sample['ticker'])['Performance (YTD)']))

    def test_five_year_extremes_expire_old_spikes_and_keep_split_adjusted_scale(self):
        ns = functions()
        # Prices before a 2-for-1 split are already represented on the same
        # split-adjusted scale as current prices (50, not historical 100).
        frame = pd.DataFrame({'High':[50, 80, 60], 'Low':[40, 20, 45]},
                             index=pd.to_datetime(['2020-10-06','2021-10-06','2025-10-07']))
        result = ns['five_year_extremes'](frame, '2026-10-07')
        self.assertEqual(result['high'], 60.0)  # prior 80 spike is outside window
        self.assertEqual(result['low'], 45.0)  # prior low expires with the old row
        self.assertEqual(result['start'], '2025-10-07')
        self.assertIn('rolling five years', result['period'])
        self.assertEqual(result['high_date'], '2025-10-07')

    def test_five_year_extremes_short_listing_reports_available_range(self):
        ns = functions()
        frame = pd.DataFrame({'High':[12.0], 'Low':[8.0]},
                             index=pd.to_datetime(['2025-04-01']))
        result = ns['five_year_extremes'](frame, '2026-10-07')
        self.assertEqual((result['high'], result['low']), (12.0, 8.0))
        self.assertEqual((result['start'], result['end']), ('2025-04-01','2025-04-01'))
        self.assertIn('available 2025-04-01 to 2025-04-01', result['period'])

    def test_five_year_cache_reuses_only_same_schema_and_snapshot_date(self):
        ns = functions()
        dated = {'__meta__': {'schema_version': 1, 'target_date': '2026-10-07'},
                 'ABC': {'All-Time High': 30, 'All-Time Low': 5}}
        self.assertEqual(ns['five_year_cache_for_date'](dated, '2026-10-07'), dated)
        for invalid in [
            None,
            {'__meta__': None},
            {'ABC': {'All-Time High': 999, 'All-Time Low': 0}},
            {'__meta__': {'schema_version': 1, 'target_date': '2026-10-06'},
             'ABC': {'All-Time High': 999, 'All-Time Low': 0}},
            {'__meta__': {'schema_version': 0, 'target_date': '2026-10-07'},
             'ABC': {'All-Time High': 999, 'All-Time Low': 0}},
        ]:
            result = ns['five_year_cache_for_date'](invalid, '2026-10-07')
            self.assertEqual(list(result), ['__meta__'])
            self.assertEqual(result['__meta__']['target_date'], '2026-10-07')

    def test_five_year_download_dates_are_snapshot_anchored_and_bad_prices_missing(self):
        ns = functions()
        self.assertEqual(ns['five_year_history_request']('2026-10-07'),
                         ('2021-10-07', '2026-10-08'))
        frame = pd.DataFrame({'High':[-1, np.inf, 8], 'Low':[0, -2, np.nan]},
                             index=pd.to_datetime(['2025-01-01','2025-02-01','2025-03-01']))
        values = ns['five_year_extremes'](frame, '2026-10-07')
        self.assertEqual(values['high'], 8.0)
        self.assertTrue(pd.isna(values['low']))

    def test_actual_yahoo_primary_and_retry_units(self):
        ns=functions(); mock_info(ns,{'debtToEquity':188.37})
        result=ns['fetch_company_bundle']('SAIC')
        self.assertNotIn('Fundamental Error',result)
        self.assertAlmostEqual(result['Total Debt/Equity'],1.8837)
        self.assertAlmostEqual(ns['fetch_selected_enrichment']('SAIC')['Debt Equity Enriched'],1.8837)

    def test_actual_fmp_ratio_stays_ratio(self):
        ns=functions(); mock_info(ns,{})
        ns['FMP_API_KEY']='offline mock; never a credential'
        ns['fmp_get']=lambda endpoint,params: [{'debtToEquityRatioTTM':1.29}] if endpoint=='ratios-ttm' else []
        self.assertAlmostEqual(ns['fetch_selected_enrichment']('DSGR')['Debt Equity Enriched'],1.29)

    def test_cache_migration_once_preserves_unrelated_fields(self):
        ns=functions()
        primary={'data':{'Total Debt/Equity':188.37,'Sales':42}}
        self.assertTrue(ns['migrate_primary_debt_equity_cache_record'](primary))
        self.assertAlmostEqual(primary['data']['Total Debt/Equity'],1.8837)
        self.assertFalse(ns['migrate_primary_debt_equity_cache_record'](primary))
        self.assertAlmostEqual(primary['data']['Total Debt/Equity'],1.8837)
        self.assertEqual(primary['data']['Sales'],42)
        for legacy in [188.37,1.8837]:
            record={'data':{'Debt Equity Enriched':legacy,'Sales Enriched':42}}
            self.assertTrue(ns['migrate_selected_debt_equity_cache_record'](record))
            self.assertNotIn('Debt Equity Enriched',record['data'])
            self.assertEqual(record['data']['Sales Enriched'],42)
            record['data']['Debt Equity Enriched']=1.8837
            self.assertFalse(ns['migrate_selected_debt_equity_cache_record'](record))
            self.assertAlmostEqual(record['data']['Debt Equity Enriched'],1.8837)

    def test_three_sourced_ttm_values_and_reject_incomplete_future(self):
        ns=functions()
        for sample in SAMPLE['ttm']:
            with self.subTest(ticker=sample['ticker']):
                cik=int(re.search(r'CIK(\d+)',sample['source_url'])[1])
                records=list(sample['components'].values())
                payload={'cik':cik,'facts':{'us-gaap':{sample['tag']:{'units':{'USD':records}}}}}
                out=ns['sec_ttm_sales'](payload)
                self.assertEqual(out['value'],sample['value'])
                self.assertEqual(out['value'],sample['finviz'])
                self.assertEqual(out['source_url'],sample['source_url'])
                incomplete=copy.deepcopy(payload)
                incomplete['facts']['us-gaap'][sample['tag']]['units']['USD']=records[:2]
                self.assertIsNone(ns['sec_ttm_sales'](incomplete))
                # Move the decision cutoff before the actual current-YTD filing.
                cutoff=dt.date.fromisoformat(sample['components']['current_YTD']['filed'])-dt.timedelta(days=1)
                self.assertIsNone(ns['sec_ttm_sales'](payload,cutoff))

    def test_six_real_news_items_peer_rejection_urls_cutoff(self):
        ns=functions(); payload=SAMPLE['news']
        self.assertEqual(len(payload),6)
        parsed=ns['parse_news_items'](payload,'APPS','Digital Turbine, Inc.')
        self.assertEqual(len(parsed),2)
        self.assertTrue(all('Similarweb' not in title for _,title,_ in parsed))
        ns['yf']=types.SimpleNamespace(
            Ticker=lambda symbol:types.SimpleNamespace(get_news=lambda **kwargs:payload),
            Search=lambda *args, **kwargs:types.SimpleNamespace(news=[], response={'news': []}),
        )
        out=ns['fetch_recent_news']('APPS','Digital Turbine, Inc.')
        self.assertEqual(out['News Count Lookback'],2)
        self.assertTrue(out['News URL'].startswith('https://'))
        self.assertTrue(out['News URL 2'].startswith('https://'))
        self.assertNotIn('Similarweb',out['Daily Digest'])
        self.assertFalse(out['Earnings/Guidance Flag'])
        self.assertLessEqual(pd.Timestamp(out['News Published At']),pd.Timestamp(CUTOFF))
        # Same genuine payload, decision before every publication: no future news.
        ns['NOW_ET']=min(timestamp for timestamp,_,_ in parsed).to_pydatetime()-dt.timedelta(seconds=1)
        earlier=ns['fetch_recent_news']('APPS','Digital Turbine, Inc.')
        self.assertEqual(earlier['News Count Lookback'],0)
        self.assertEqual(earlier['Daily Digest'],'')

    def test_wrong_label_migration_and_unverified_zero_volume(self):
        ns=functions(); label=SAMPLE['labels']
        cache={label['ticker']:{'data':{'EPS Growth This Year':label['annual_growth'],
                                     'Last Earnings Report Date':label['fiscal_period']}}}
        out=ns['migrate_yahoo_label_cache'](cache)[label['ticker']]['data']
        self.assertTrue(pd.isna(out['EPS Growth This Year']))
        self.assertTrue(pd.isna(out['Last Earnings Report Date']))
        self.assertEqual(out['EPS Fiscal Period End'],label['fiscal_period'])
        self.assertEqual(ns['migrate_yahoo_label_cache'](cache)[label['ticker']]['data']['EPS Fiscal Period End'],label['fiscal_period'])
        self.assertTrue(pd.isna(ns['verified_yahoo_extended_volume'](pd.Series([label['afterhours_volume']]))))
        self.assertTrue(pd.isna(ns['verified_yahoo_extended_volume'](pd.Series([None]))))

    def test_fiscal_period_never_becomes_announcement_date(self):
        ns=functions()
        tree=ast.parse((ROOT/'collectors/smcolab_extended.py').read_text())
        function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='latest_earnings_surprise')
        exec(compile(ast.Module(body=[function],type_ignores=[]),'<actual earnings function>','exec'),ns)
        history=pd.DataFrame({'epsEstimate':[0.35],'epsActual':[0.42],'surprisePercent':[0.20]},index=pd.to_datetime(['2026-07-31']))
        ticker=types.SimpleNamespace(get_earnings_history=lambda:history)
        result=ns['latest_earnings_surprise'](ticker)
        self.assertEqual(result['EPS Fiscal Period End'],'2026-07-31')
        self.assertTrue(pd.isna(result['Last Earnings Report Date']))
        self.assertEqual(result['EPS Surprise'],20.0)

    def _retry(self, base, rows):
        source=(ROOT/'collectors/smcolab_extended.py').read_text()
        start=source.index('    if retry_news_rows:')
        end=source.index('# Calculate beta locally',start)
        ns={'pd':pd,'np':np,'result_df':pd.DataFrame([base]),'retry_news_rows':rows}
        exec(compile(textwrap.dedent(source[start:end]),'<actual news retry merge>','exec'),ns)
        return ns['result_df'].iloc[0]

    def test_news_retry_failure_does_not_crash(self):
        row=self._retry({'Yahoo Ticker':'APPS','News Title':np.nan},[{'Yahoo Ticker':'APPS'}])
        self.assertTrue(pd.isna(row['News Title']))

    def test_news_retry_keeps_title_url_digest_flags_aligned(self):
        base={'Yahoo Ticker':'APPS','News Title':np.nan,'Daily Digest':'','News URL':np.nan,'Earnings/Guidance Flag':False}
        retry={'Yahoo Ticker':'APPS','News Title':'Digital Turbine earnings','Daily Digest':'Digital Turbine earnings','News URL':'https://example.com/event','Earnings/Guidance Flag':True}
        row=self._retry(base,[retry])
        self.assertEqual(row['News Title'],retry['News Title'])
        self.assertEqual(row['News URL'],retry['News URL'])
        self.assertEqual(row['Daily Digest'],retry['Daily Digest'])
        self.assertTrue(row['Earnings/Guidance Flag'])
        self.assertFalse(any(name.endswith(' Retry') for name in row.index))


if __name__ == '__main__':
    unittest.main(verbosity=2)
