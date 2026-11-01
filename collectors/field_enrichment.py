"""Validated public-field enrichment, with bounded requests and source evidence.

Finviz exports are test fixtures only; production never requests Finviz data.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import gzip
import io
import json
import math
from numbers import Integral, Real
import os
from pathlib import Path
import re
import time
from urllib.parse import urlparse

import pandas as pd
import requests


TV_URL = 'https://scanner.tradingview.com/america/scan'
FINRA_FILES = 'https://www.finra.org/finra-data/browse-catalog/equity-short-interest/files'
TV_COLUMNS = [
    'name', 'is_primary', 'time', 'currency', 'float_shares_outstanding_current',
    'earnings_per_share_fy', 'earnings_per_share_forecast_next_fy',
    'earnings_per_share_forecast_next_fq', 'earnings_per_share_diluted_yoy_growth_fq',
    'eps_surprise_percent_fq', 'revenue_surprise_percent_fq', 'revenue_fq',
    'revenue_forecast_fq', 'gross_margin', 'operating_margin',
    'enterprise_value_ebitda_ttm', 'fiscal_period_end_fq', 'fiscal_period_end_fy',
    'earnings_release_trading_date_fq', 'beta_5_year', 'recommendation_mark',
    'total_shares_outstanding_current',
    'quick_ratio_fq', 'long_term_debt_to_equity_fq',
    'long_term_debt_fq', 'shrhldrs_equity_fq',
]
DIRECT_FIELDS = {
    'Shares Float': 'float_shares_outstanding_current',
    'Beta': 'beta_5_year',
    'Analyst Recom': 'recommendation_mark',
    'EPS Next Q': 'earnings_per_share_forecast_next_fq',
    'EPS Growth Quarter Over Quarter': 'earnings_per_share_diluted_yoy_growth_fq',
    'EPS Surprise': 'eps_surprise_percent_fq',
    'Revenue Surprise %': 'revenue_surprise_percent_fq',
    'Gross Margin': 'gross_margin', 'Operating Margin': 'operating_margin',
    'EV/EBITDA': 'enterprise_value_ebitda_ttm',
}
UNVERIFIED = [
    'Shares Outstanding', 'Market Cap', 'Float %', 'Insider Ownership',
    'Insider Transactions % Est', 'Institutional Ownership',
    'Institutional Transactions % Est', 'Beta', 'Trades', 'Performance (4 Hours)',
    'After-Hours Close', 'After-Hours Change', 'After-Hours Volume',
]


def number(value):
    if isinstance(value, bool):
        return None
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (ValueError, TypeError):
        return None


def json_safe(value):
    """Missing numeric metadata is JSON null, never an invalid NaN literal.

    Source values and the live frame are left intact. Broad archive rows can
    have unavailable prices even when another field has verified evidence.
    """
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, bool):
        return value
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        return float(value) if math.isfinite(value) else None
    return value


def analyst_rating(value):
    """Empirically validated scanner 1..3 scale mapped to benchmark 1..5."""
    rating = number(value)
    return 2 * rating - 1 if rating is not None and 1 <= rating <= 3 else None


def annual_growth(actual, forecast):
    a, f = number(actual), number(forecast)
    return 100 * (f-a)/abs(a) if a not in (None, 0) and f is not None else None


def fiscal_year_eps_growth(prior_actual, current_forecast, prior_fy, forecast_fy):
    """Growth from prior reported FY EPS to forecast for the immediately following FY.

    Fiscal-year identities are required: matching two numeric EPS values alone can
    silently compare different horizons. Returns None when the source omits IDs.
    """
    if not prior_fy or not forecast_fy or str(prior_fy) == str(forecast_fy):
        return None
    try:
        if int(forecast_fy) != int(prior_fy) + 1:
            return None
    except (TypeError, ValueError):
        return None
    prior, forecast = number(prior_actual), number(current_forecast)
    return 100 * (forecast-prior)/abs(prior) if prior not in (None, 0) and forecast is not None else None


def yahoo_current_fy_eps_growth(estimate_table):
    """Parse yfinance get_earnings_estimate() 0y row using its documented columns.

    ``0y.avg`` is the current-fiscal-year GAAP EPS estimate and ``0y.yearAgoEps``
    is its prior-year comparison. The helper never uses 1y/next-FY estimates.
    """
    try:
        if estimate_table is None or estimate_table.empty or '0y' not in estimate_table.index:
            return {'value': None, 'status': 'MISSING_CURRENT_FY_ESTIMATE'}
        row = estimate_table.loc['0y']
        if isinstance(row, pd.DataFrame):
            return {'value': None, 'status': 'AMBIGUOUS_CURRENT_FY_ROW'}
        forecast, prior = number(row.get('avg')), number(row.get('yearAgoEps'))
        if forecast is None or prior is None:
            return {'value': None, 'status': 'MISSING_CURRENT_OR_PRIOR_FY_EPS'}
        if prior == 0:
            return {'value': None, 'status': 'ZERO_PRIOR_FY_EPS'}
        return {'value': 100*(forecast-prior)/abs(prior), 'status': 'OK',
                'source': 'Yahoo get_earnings_estimate 0y row',
                'definition': 'current_fy_gaap_eps_estimate_change_vs_absolute_prior_year_eps_v1',
                'basis': 'change_vs_absolute_prior_year_eps',
                'fiscal_horizon': '0y current fiscal year', 'forecast_eps': forecast,
                'prior_year_eps': prior, 'unit': 'percentage_points'}
    except (AttributeError, KeyError, TypeError, ValueError):
        return {'value': None, 'status': 'INVALID_CURRENT_FY_ESTIMATE_INPUT'}


def revenue_surprise_candidate(values, *, cutoff=None):
    """Validate a same-period/currency/unit actual-consensus revenue pair.

    TradingView's reported and forecast values are from its same quarterly
    revenue metric; absent currency, period, release-date or raw-pair evidence
    means we retain the candidate as unavailable.
    """
    actual = number(values.get('revenue_fq'))
    estimate = number(values.get('revenue_forecast_fq'))
    period = iso_day(values.get('fiscal_period_end_fq'))
    currency = values.get('currency')
    released = iso_day(values.get('earnings_release_trading_date_fq'))
    direct = number(values.get('revenue_surprise_percent_fq'))
    if (actual is None or actual < 0 or estimate is None or estimate <= 0 or not period
            or not isinstance(currency, str) or not currency.strip()
            or not released or period > released
            or (cutoff and (released > str(cutoff) or period > str(cutoff)))):
        return {'status': 'UNVERIFIED_PERIOD_CURRENCY_UNITS_OR_RELEASE', 'value': None}
    calculated = 100 * (actual-estimate)/abs(estimate)
    if direct is None or abs(calculated-direct) > max(.1, abs(direct)*.01):
        return {'status': 'SOURCE_PERCENT_MISMATCH', 'value': None}
    return {'status': 'OK_MATCHED_PERIOD', 'value': calculated, 'actual': actual,
            'estimate': estimate, 'period': period, 'currency': currency.strip().upper(),
            'unit': 'TradingView revenue metric units', 'release_date': released}


def iso_day(value):
    if value is None:
        return None
    try:
        n=number(value)
        if n is not None:
            return datetime.fromtimestamp(n,timezone.utc).date().isoformat() if n>0 else None
        return pd.Timestamp(value).date().isoformat()
    except (ValueError,TypeError,OverflowError):
        return None


def differs(field, candidate, previous):
    a, b = number(candidate), number(previous)
    if a is None or b is None:
        return False
    if field == 'Beta':
        return abs(a-b) > .05
    if field == 'Analyst Recom':
        return abs(a-b) > .15
    if field in ('Shares Float', 'Shares Outstanding'):
        return abs(a-b) > max(.005, abs(b)*.01)
    if field == 'EPS Next Q':
        return abs(a-b) > max(.02, abs(b)*.05)
    if field in ('Short Ratio', 'Short Interest', 'EV/EBITDA', 'Quick Ratio'):
        return abs(a-b) > max(.005, abs(b)*.05)
    return abs(a-b) > .5


def symbol(row):
    return str(row.get('Ticker') or row.get('Yahoo Ticker') or '').upper().replace('-', '.')


def summarize_volume(bars, session_date, cutoff):
    """Require 63 unique completed-session bars; do not accept partial pagination."""
    by_date = {}
    for bar in bars:
        timestamp = pd.Timestamp(bar['t'])
        day = timestamp.tz_convert('America/New_York').date()
        volume = number(bar.get('v'))
        if day <= session_date and timestamp <= cutoff and volume is not None and volume >= 0:
            by_date[day] = volume
    dates = sorted(by_date)[-63:]
    if len(dates) != 63 or dates[-1] != session_date:
        return None
    average = sum(by_date[d] for d in dates)/63
    return {'value': average, 'first_session': str(dates[0]),
            'last_session': str(dates[-1]), 'session_count': 63}


class TestedEnrichment:
    def __init__(self, session_date, cutoff, cache_dir, evidence_dir, *, session=None, budget_seconds=120, market_close=None):
        self.target = pd.Timestamp(session_date).date()
        self.cutoff = pd.Timestamp(cutoff).tz_convert('UTC')
        self.market_close = pd.Timestamp(market_close) if market_close is not None else pd.Timestamp(str(self.target)+' 16:00',tz='America/New_York')
        self.captured_at = datetime.now(timezone.utc).isoformat()
        self.capture_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        self.cache_dir = Path(cache_dir)/'tested_fields'
        self.root = Path(evidence_dir)
        self.out = self.root/self.capture_id
        self.out.mkdir(parents=True, exist_ok=True)
        self.http = session or requests.Session()
        self.deadline = time.monotonic()+budget_seconds
        self.tv = {}
        self.tv_meta = {}
        self.short = {}
        self.short_meta = {}
        self.fields = {}
        self.errors = []
        self.tv_loaded = False
        self.request_attempts = 0
        self.request_receipts = []

    def save(self, name, value):
        path = self.out/name
        text=json.dumps(json_safe(value), indent=2, allow_nan=False, default=str)+'\n'
        if name.endswith('.gz'):
            with gzip.open(path,'wt',encoding='utf-8') as handle:
                handle.write(text)
        else:
            path.write_text(text)
        return str(path)

    @staticmethod
    def reference(path):
        try:
            return str(Path(path).resolve().relative_to(Path(__file__).resolve().parents[1]))
        except ValueError:
            return str(path)

    def request(self, url, *, payload=None, headers=None, params=None, name):
        if time.monotonic() >= self.deadline:
            self.errors.append({'source':name,'status':'TIME_BUDGET_EXHAUSTED'})
            return None
        meta = {'source_url':url, 'fetched_at':datetime.now(timezone.utc).isoformat()}
        started = time.monotonic()
        host = urlparse(url).hostname or ''
        provider = ('TradingView scanner' if host == 'scanner.tradingview.com' else
                    'SEC' if host == 'sec.gov' or host.endswith('.sec.gov') else
                    'FINRA' if host == 'finra.org' or host.endswith('.finra.org') else
                    'Alpaca field adapter' if host.endswith('.alpaca.markets') else host)
        receipt = {'provider': provider, 'source': name, 'status': 'STARTED'}
        self.request_receipts.append(receipt)
        try:
            timeout = max(.1, min(10, self.deadline-time.monotonic()))
            self.request_attempts += 1
            response = self.http.request('POST' if payload is not None else 'GET', url,
                json=payload, params=params, headers={'User-Agent':'AI-Screener/1.0',
                'Accept':'application/json', **(headers or {})}, timeout=timeout)
            meta['http_status'] = response.status_code
            receipt['http_status'] = response.status_code
            response.raise_for_status()
            data = response.json()
            receipt['status'] = 'OK'
            self.save(name+'.json.gz', {'request':{'url':url,'params':params,'payload':payload},
                                     'metadata':meta,'response':data})
            return data, meta
        except Exception as exc:
            receipt.update(status='SOURCE_UNAVAILABLE', error_type=type(exc).__name__)
            meta.update(status='SOURCE_UNAVAILABLE',error_type=type(exc).__name__)
            self.errors.append(meta)
            self.save(name+'_error.json', meta)
            return None
        finally:
            receipt['duration_seconds'] = round(time.monotonic() - started, 3)
            try:
                self.save_request_report()
            except (OSError, TypeError, ValueError):
                pass

    def save_request_report(self):
        """Keep actual adapter use visible even when another adapter later fails."""
        providers = {}
        for record in self.request_receipts:
            stats = providers.setdefault(record['provider'], {'requests': 0,
                'http_statuses': [], 'failures': 0, 'duration_seconds': 0.0})
            stats['requests'] += 1
            if 'http_status' in record:
                stats['http_statuses'].append(record['http_status'])
            stats['failures'] += int(record['status'] != 'OK')
            stats['duration_seconds'] += record.get('duration_seconds', 0)
        report = {'providers': providers, 'requests': self.request_receipts,
                  'capture_id': self.capture_id, 'source_date': None,
                  'source_date_note': 'Retrieval time is not a historical source date.'}
        self.save('tested_sources_report.json', report)
        output = os.environ.get('SCREENER_SOURCE_OUTPUT_DIR')
        if output:
            # Reporting must never undo accepted fields or block CSV delivery.
            try:
                from screener.compact import atomic_json
                atomic_json(Path(output) / 'tested_sources_report.json', report)
            except (OSError, ValueError):
                pass

    def load_tradingview(self, tickers):
        self.tv_loaded = True
        for start in range(0, len(tickers), 200):
            batch = tickers[start:start+200]
            payload = {'symbols':{'tickers':[f'{e}:{t}' for t in batch for e in ('NASDAQ','NYSE','AMEX')]},
                       'columns':TV_COLUMNS, 'range':[0,len(batch)*3],
                       'filter':[{'left':'is_primary','operation':'equal','right':True}]}
            result = self.request(TV_URL,payload=payload,name=f'tradingview_{start}')
            if result is None:
                continue
            data, meta = result
            grouped = {}
            for item in data.get('data',[]):
                t = item['s'].split(':',1)[1]
                if t in batch:
                    grouped.setdefault(t,[]).append((item['s'],dict(zip(TV_COLUMNS,item['d']))))
            for t, items in grouped.items():
                if len(items) == 1:
                    self.tv[t] = items[0][1]
                    self.tv_meta[t] = {**meta, 'source_symbol':items[0][0]}
                else:
                    self.errors.append({'ticker':t,'status':'AMBIGUOUS_LISTING'})

    def replace(self, frame, index, ticker, field, candidate, meta, definition, *, status='OK', period_end=None, allow=True):
        previous = number(frame.at[index,field]) if field in frame else None
        value = number(candidate)
        conflict = allow and differs(field,value,previous)
        state = ('CONFLICTING_SOURCES' if conflict else status) if value is not None else 'MISSING_CANDIDATE'
        record = {**meta,'candidate':value,'previous_value':previous,
                  'previous_source':'collector before tested enrichment',
                  'value':value if value is not None and allow else previous,
                  'value_source':meta.get('source') if value is not None and allow else 'collector before tested enrichment',
                  'definition_version':definition,'period_end':period_end,
                  'status':state,'conflict':conflict,'used_candidate':value is not None and allow,
                  'source_asof':meta.get('source_asof'), 'calculated_at':self.captured_at}
        self.fields.setdefault(ticker,{})[field] = record
        if value is not None and allow:
            frame.loc[index,field] = value
        return record

    def apply_tradingview(self, frame, *, float_only=False):
        if not self.tv_loaded:
            self.load_tradingview(list(dict.fromkeys(symbol(r) for _,r in frame.iterrows())))
        for index,row in frame.iterrows():
            t = symbol(row)
            values = self.tv.get(t,{})
            meta = {**self.tv_meta.get(t,{}),'source':'TradingView scanner', 'unit':'shares'}
            selected = {'Shares Float':DIRECT_FIELDS['Shares Float']} if float_only else DIRECT_FIELDS
            for field,column in selected.items():
                # Float applied before filters must not be compared to itself again.
                if not float_only and field == 'Shares Float' and field in self.fields.get(t,{}):
                    continue
                industry = str(row.get('Industry','')).lower()
                bank = 'bank' in industry
                financial = bank or 'insurance' in industry
                candidate = values.get(column)
                revenue = revenue_surprise_candidate(values, cutoff=self.target.isoformat()) if field == 'Revenue Surprise %' else None
                if field == 'Revenue Surprise %':
                    candidate = revenue.get('value')
                if field == 'Analyst Recom':
                    candidate = analyst_rating(candidate)
                allow = not ((bank and field == 'Operating Margin') or (financial and field == 'EV/EBITDA'))
                if field == 'EV/EBITDA' and number(candidate) is not None and number(candidate) <= 0:
                    allow = False
                state = 'NONCOMPARABLE_FINANCIAL' if not allow else 'OK'
                if field == 'Shares Float' and number(candidate) is not None and number(candidate) <= 0:
                    candidate = None
                record=self.replace(frame,index,t,field,candidate,
                    {**meta,'source_field':column,'unit':'shares' if field=='Shares Float' else 'USD/share' if field=='EPS Next Q' else 'ratio' if field in ('EV/EBITDA','Beta') else 'rating_1_to_5' if field=='Analyst Recom' else 'percentage_points'},
                    ('tradingview_recommendation_mark_rescaled_1_to_5_v1' if field == 'Analyst Recom' else 'tradingview_'+column+'_v1'),status=state,
                    period_end=iso_day(values.get('fiscal_period_end_fq')) if field not in ('Shares Float','EPS Next Q','Beta','Analyst Recom') else None,allow=allow)
                if field == 'EPS Next Q':
                    record['estimate_period_status']='PROVIDER_NEXT_FQ_UNVERIFIED'
                if field == 'Revenue Surprise %':
                    record['candidate_validation_status'] = revenue.get('status', 'SOURCE_UNAVAILABLE')
                    record.update({key: value for key, value in revenue.items() if key not in {'value', 'status'}})
                    if number(frame.loc[index].get('Revenue Surprise %')) is None:
                        frame.loc[index, 'Revenue Surprise Status'] = revenue.get('status', 'SOURCE_UNAVAILABLE')
                if record['used_candidate'] and field == 'Shares Float':
                    frame.loc[index,'Float Source'] = 'TradingView float shares'
                if record['used_candidate'] and field == 'Revenue Surprise %':
                    frame.loc[index,'Revenue Surprise Source'] = 'TradingView reported vs consensus'
                    frame.loc[index,'Revenue Surprise Actual'] = revenue['actual']
                    frame.loc[index,'Revenue Surprise Estimate'] = revenue['estimate']
                    frame.loc[index,'Revenue Surprise Date'] = revenue['release_date']
                    for key, col in [('Status','status'),('Period','period'),('Currency','currency'),('Unit','unit'),('Retrieved At',None)]:
                        frame.loc[index,'Revenue Surprise '+key] = self.captured_at if col is None else revenue[col]
            if not float_only:
                # These fields are the reported current FY and next FY estimate;
                # they do not establish the prior-actual/current-forecast pair.
                self.replace(frame,index,t,'EPS Growth This Year',None,
                    {**meta,'unit':'percentage_points','actual_eps':values.get('earnings_per_share_fy'),
                     'forecast_eps':None,'status':'MISSING_MATCHED_FISCAL_YEAR_IDENTITY'},
                    'prior_reported_fy_to_current_forecast_fy_abs_base_v2',period_end=iso_day(values.get('fiscal_period_end_fy')))
        return frame

    def load_finra(self):
        # Use links to already-published files; never guess a future publication.
        try:
            remaining = self.deadline-time.monotonic()
            if remaining <= 0:
                return
            response=self.http.get(FINRA_FILES,timeout=min(10,remaining))
            response.raise_for_status()
            links=re.findall(r'https://cdn\.finra\.org/equity/otcmarket/biweekly/shrt(\d{8})\.csv',response.text)
            eligible=[x for x in set(links) if datetime.strptime(x,'%Y%m%d').date() <= self.cutoff.date()]
            if not eligible:
                raise ValueError('No published FINRA file link')
            stamp=max(eligible)
            filename='shrt'+stamp+'.csv'
            url='https://cdn.finra.org/equity/otcmarket/biweekly/'+filename
            shared=self.root/'finra'/(filename+'.gz')
            shared.parent.mkdir(parents=True,exist_ok=True)
            if not shared.exists():
                remaining=self.deadline-time.monotonic()
                if remaining <= 0:
                    return
                response=self.http.get(url,timeout=min(10,remaining))
                response.raise_for_status()
                if len(response.content)>6_000_000:
                    raise ValueError('FINRA response too large')
                with gzip.open(shared,'wb') as handle:
                    handle.write(response.content)
            with gzip.open(shared,'rt',encoding='utf-8-sig') as handle:
                raw=handle.read()
            dialect=csv.Sniffer().sniff(raw[:4000],delimiters=',|\t')
            for row in csv.DictReader(io.StringIO(raw),dialect=dialect):
                if row.get('symbolCode'):
                    self.short[row['symbolCode']]=row
            self.short_meta={'source':'FINRA reported short interest', 'source_url':url,
                'source_asof':datetime.strptime(stamp,'%Y%m%d').date().isoformat(),
                'fetched_at':datetime.now(timezone.utc).isoformat(),'raw_file':self.reference(shared),
                'publication_date':None,'publication_status':'PUBLIC_LINK_OBSERVED'}
            self.save('finra_metadata.json',self.short_meta)
        except Exception as exc:
            self.errors.append({'source':'FINRA','status':'SOURCE_UNAVAILABLE','error_type':type(exc).__name__})

    def alpaca_volume(self, tickers):
        key,secret=os.environ.get('ALPACA_API_KEY'),os.environ.get('ALPACA_SECRET_KEY')
        if not key or not secret:
            return {}
        # Basic SIP permits completed history only; never switch to partial IEX.
        end=min(self.cutoff, pd.Timestamp.now(tz='UTC')-pd.Timedelta(minutes=16))
        if end < self.market_close:
            return {}
        if end.tz_convert('America/New_York').date() < self.target:
            return {}
        result={}
        headers={'APCA-API-KEY-ID':key,'APCA-API-SECRET-KEY':secret}
        for start in range(0,len(tickers),60):
            batch=tickers[start:start+60]
            params={'symbols':','.join(t.replace('.','-') for t in batch),'feed':'sip','timeframe':'1Day',
                    'start':(pd.Timestamp(self.target)-pd.Timedelta(days=150)).strftime('%Y-%m-%dT00:00:00Z'),
                    'end':end.isoformat(),'adjustment':'split','sort':'asc','limit':10000}
            bars={}; complete=False
            for page in range(3):
                response=self.request('https://data.alpaca.markets/v2/stocks/bars',params=params,headers=headers,
                                      name=f'alpaca_volume_{start}_{page}')
                if response is None:
                    break
                data,meta=response
                for t,bb in (data.get('bars') or {}).items():
                    bars.setdefault(t.replace('-','.'),[]).extend(bb)
                token=data.get('next_page_token')
                if not token:
                    complete=True
                    break
                params['page_token']=token
            if complete:
                for t,bb in bars.items():
                    volume=summarize_volume(bb,self.target,end)
                    if volume and volume['value']>0:
                        result[t]={**volume,'source':'Alpaca historical SIP daily bars',
                                   'fetched_at':meta['fetched_at'],'source_asof':str(self.target)}
        return result

    def apply_short_interest(self, frame):
        self.load_finra()
        if not self.short:
            for index,row in frame.iterrows():
                for field in ('Short Interest','Short Float','Short Ratio'):
                    self.replace(frame,index,symbol(row),field,None,{'source':'FINRA'},'finra_v1')
            return frame
        tickers=[symbol(r) for _,r in frame.iterrows() if symbol(r) in self.short]
        volumes=self.alpaca_volume(tickers)
        for index,row in frame.iterrows():
            t=symbol(row); short=self.short.get(t,{})
            qty=number(short.get('currentShortPositionQuantity'))
            floating=number(row.get('Shares Float'))
            volume=volumes.get(t,{})
            avg=number(volume.get('value'))
            items=[('Short Interest',qty,'reported_short_position_shares',{'unit':'shares'}),
                   ('Short Float',100*qty/floating if qty is not None and floating and floating>0 else None,
                    'reported_short_position_over_float_v1',{'unit':'percentage_points','float_denominator':floating,
                    'float_source':row.get('Float Source')}),
                   ('Short Ratio',qty/avg if qty is not None and avg else None,
                    'reported_short_position_over_63_session_sip_volume_v1',{'unit':'days','volume':volume})]
            for field,value,definition,extra in items:
                self.replace(frame,index,t,field,value,{**self.short_meta,**extra},definition)
        return frame

    def finalize(self, frame):
        for index,row in frame.iterrows():
            t=symbol(row)
            for field in UNVERIFIED:
                if field in frame:
                    self.fields.setdefault(t,{}).setdefault(field,{'value':number(row[field]),
                        'status':'UNVERIFIED_DEFINITION','conflict':False,'used_candidate':False,
                        'source':'existing collector','source_asof':None,'calculated_at':self.captured_at})
            conflicts=[f for f,r in self.fields.get(t,{}).items() if r.get('conflict')]
            frame.loc[index,'Enrichment Conflict Fields']='; '.join(conflicts)
            frame.loc[index,'Enrichment Source Status']='; '.join(sorted({e.get('status','') for e in self.errors})) or 'SOURCES_RETRIEVED'
            frame.loc[index,'Field Provenance File']=self.reference(self.out/'field_provenance.json')
        self.save('field_provenance.json',{'capture_id':self.capture_id,'captured_at':self.captured_at,
            'target_session':str(self.target),'decision_cutoff':self.cutoff.isoformat(),
            'fields':self.fields,'errors':self.errors})
        return frame
