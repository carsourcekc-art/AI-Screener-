import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
import pandas as pd


def insider_function(clock, response):
    tree = ast.parse(Path('collectors/smcolab_extended.py').read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'fetch_insider_data')
    get = Mock(return_value=response)
    env = {'np':np, 'pd':pd, 'time':SimpleNamespace(monotonic=clock, sleep=lambda _:None),
           'requests':SimpleNamespace(get=get), 'INSIDER_STAGE_DEADLINE':100.,
           'safe_number':lambda x: pd.to_numeric(x,errors='coerce'),
           'output_symbol':lambda x:x, 'SEC_TICKER_MAP':{'TEST':{'SEC CIK':1}},
           'SEC_HEADERS':{}, 'TARGET_DATE_STR':'2026-10-02', 'INSIDER_LOOKBACK_DAYS':180,
           'INSIDER_MAX_FORM4_FILINGS':20, '_parse_form4_transactions':lambda _: []}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'<actual insider function>','exec'), env)
    return env['fetch_insider_data'], get


def test_expired_budget_returns_missing_without_requests():
    fn, get = insider_function(lambda:101., None)
    result = fn('TEST', 10., 1000.)
    get.assert_not_called()
    assert pd.isna(result['Insider Transactions % Est'])
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'budget' in result['Insider Activity Flag']


def test_too_many_filings_is_unverified_not_partial_percentage():
    recent={'form':['4']*21,'accessionNumber':['1']*21,'primaryDocument':['x.xml']*21,'filingDate':['2026-09-25']*21}
    response=SimpleNamespace(ok=True,json=lambda:{'filings':{'recent':recent}})
    fn, get=insider_function(lambda:1.,response)
    result=fn('TEST',10.,1000.)
    assert get.call_count == 1
    assert pd.isna(result['Insider Transactions % Est'])
    assert 'filing limit' in result['Insider Activity Flag']


def test_failed_filing_is_unverified_not_zero():
    recent={'form':['4'],'accessionNumber':['1'],'primaryDocument':['x.xml'],'filingDate':['2026-09-25']}
    response=SimpleNamespace(ok=True,json=lambda:{'filings':{'recent':recent}})
    fn,get=insider_function(lambda:1.,response)
    get.side_effect=[response,SimpleNamespace(ok=False)]
    result=fn('TEST',10.,1000.)
    assert pd.isna(result['Insider Transactions % Est'])
    assert pd.isna(result['Insider Buy Count 180D'])
    assert 'request failed' in result['Insider Activity Flag']
