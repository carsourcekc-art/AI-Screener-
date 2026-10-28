"""Offline regression checks only; synthetic adapters never contact providers."""
import csv
import io
import json
from pathlib import Path
import sys
import unittest
import tempfile
import textwrap
from screener.missing_field_runner import (create_session, load, pending_work,
    record_result, register_control, run_adapters, export_session)

CUTOFF = '2026-10-23T23:59:59-04:00'


def baseline(tmp_path, fields='News Title; Revenue Surprise %', count=1):
    p = tmp_path / 'input.csv'
    cols = ['Ticker','Company','missing_fields','Price','Revenue Surprise','News Title','News 2w','News 3w','News 4w','Earnings Date']
    with p.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for i in range(count): w.writerow({'Ticker': f'T{i}', 'Company': f'Company {i}', 'missing_fields': fields, 'Price': '123.00'})
    root = tmp_path / 'session'
    create_session(p, root, CUTOFF)
    return p, root


def receipt(root, fields=None, ticker='T0', rid='r1'):
    m, _ = load(root)
    return {'receipt_id': rid, 'run_id': m['run_id'], 'ticker': ticker,
        'worker_id': '/actual/worker', 'observed_at': '2026-10-28T01:00:00+00:00',
        'queries': ['Company T0 news and financials'], 'opened_urls': ['https://issuer.test/release'],
        'results': fields or {'News Title': {'outcome': 'FOUND', 'value': 'Issuer reports results',
            'publication_date': '2026-10-20','url': 'https://issuer.test/release','reason': 'Original issuer release'}}}



class RunnerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp_path = Path(folder.name)

    def test_snapshot_unique_run_and_order(self):
        tmp_path = self.tmp_path
        p, root = baseline(tmp_path, count=50)
        assert (root / 'baseline.csv').read_bytes() == p.read_bytes()
        m,s = load(root)
        assert len(pending_work(m,s)) == 50
        assert [x['ticker'] for x in m['tickers']] == [f'T{i}' for i in range(50)]
        with self.assertRaises(FileExistsError): create_session(p,root,CUTOFF)
        with self.assertRaisesRegex(ValueError, 'pending'): export_session(root,tmp_path/'out.csv')

    def test_good_and_bad_siblings_partial_and_baseline_preserved(self):
        tmp_path = self.tmp_path
        p,root = baseline(tmp_path)
        r = receipt(root)
        r['results']['Revenue Surprise %'] = {'outcome':'FOUND','value':'9%','reason':'Undefined metric'}
        event = record_result(root,r)
        assert 'Revenue Surprise %' in event['rejected_fields']
        assert len(pending_work(*load(root))[0]['fields']) == 1
        out = tmp_path/'partial.csv'
        d = export_session(root,out,True)
        assert not d['complete']
        with out.open() as handle:
            row = next(csv.DictReader(handle))
        assert row['Price']=='123.00' and row['Revenue Surprise']==''
        assert row['News Date']=='10/20/26' and row['News Days Old']=='3d'
        assert row['Research Status']=='INCOMPLETE'
        assert (root/'baseline.csv').read_bytes()==p.read_bytes()

    def test_reject_wrong_week_or_future(self):
        tmp_path = self.tmp_path
        for field,date in [('News Title','2026-10-15'),('News 2w','2026-10-16'),('News 3w','2026-10-01'),('News 4w','2026-10-02'),('News Title','2026-10-24')]:
            folder = tmp_path / str(len(list(tmp_path.iterdir())))
            folder.mkdir()
            _,root = baseline(folder,field)
            r=receipt(root,{field:{'outcome':'FOUND','value':'Story','reason':'Source','publication_date':date,'url':'https://issuer.test/release'}})
            assert field in record_result(root,r)['rejected_fields']
            assert pending_work(*load(root))

    def test_no_result_requires_actual_research(self):
        tmp_path = self.tmp_path
        _,root = baseline(tmp_path,'News Title')
        r=receipt(root,{'News Title':{'outcome':'NOT_FOUND','reason':'No qualifying story'}})
        r['queries']=[];r['opened_urls']=[]
        assert record_result(root,r)['rejected_fields']
        assert pending_work(*load(root))

    def test_receipt_idempotency_budget_and_conflict(self):
        tmp_path = self.tmp_path
        _,root=baseline(tmp_path)
        r=receipt(root)
        record_result(root,r);record_result(root,r)
        assert load(root)[1]['tickers']['T0']['queries_used']==1
        changed=dict(r,worker_id='different')
        with self.assertRaisesRegex(ValueError, 'reused'):record_result(root,changed)
        r2=receipt(root,{'Revenue Surprise %':{'outcome':'NOT_FOUND','reason':'Searches found no estimate'}},rid='r2')
        r2['queries']=['a','b','c','d']
        assert record_result(root,r2)['rejected_fields']
        assert load(root)[1]['tickers']['T0']['budget_exceeded']

    def test_foreign_session_and_existing_field_rejected(self):
        tmp_path = self.tmp_path
        _,root=baseline(tmp_path)
        r=receipt(root); r['run_id']='another-run'
        with self.assertRaisesRegex(ValueError, 'another run'):record_result(root,r)
        r=receipt(root);r['results']['Price']={'outcome':'FOUND','value':'999'}
        with self.assertRaisesRegex(ValueError, 'Foreign requested'):record_result(root,r)

    def test_financial_cutoff_units_and_earnings_confirmation(self):
        tmp_path = self.tmp_path
        _,root=baseline(tmp_path,'Revenue Surprise %; Earnings Date')
        r=receipt(root,{'Revenue Surprise %':{'outcome':'FOUND','value':'3.0%','reason':'Reported minus consensus / consensus',
            'available_at':'2026-10-21T00:00:00-04:00','url':'https://issuer.test/release','units':'percent','period':'Q3 2026','definition':'Revenue Surprise'},
            'Earnings Date':{'outcome':'FOUND','value':'2026-11-03','reason':'Calendar estimate','url':'https://issuer.test/release',
            'available_at':'2026-10-22T00:00:00-04:00','confirmed':False}})
        e=record_result(root,r)
        assert not 'Revenue Surprise %' in e['rejected_fields']
        assert 'Earnings Date' in e['rejected_fields']

    def test_complete_export_closes_session_and_no_resume(self):
        tmp_path = self.tmp_path
        _,root=baseline(tmp_path,'News Title')
        record_result(root,receipt(root))
        d=export_session(root,tmp_path/'done.csv')
        assert d['complete'] and d['end_time']
        assert not load(root)[1]['active']
        with self.assertRaisesRegex(ValueError, '[Ee]nded'):run_adapters(root,[sys.executable,'-c','print(1)'])
        with self.assertRaisesRegex(ValueError, 'ended'):record_result(root,receipt(root,rid='r2'))

    def test_adapter_retry_only_pending_and_bounded_failure(self):
        tmp_path = self.tmp_path
        _,root=baseline(tmp_path,'News Title; News 2w')
        adapter=tmp_path/'adapter.py'
        adapter.write_text(textwrap.dedent('''
    import json,sys
    r=json.load(sys.stdin)
    f=r['fields'][0]
    x=dict(run_id=r['run_id'],ticker=r['ticker'],receipt_id=f,worker_id=r['worker_id'],observed_at='2026-10-28T00:00:00+00:00',queries=['company query'],opened_urls=[],results={f:{'outcome':'NOT_FOUND','reason':'No qualifying release in actual search'}})
    print(json.dumps(x))
    '''))
        assert not run_adapters(root,[sys.executable,str(adapter)])
        t=load(root)[1]['tickers']['T0']
        assert t['attempts']==2 and t['queries_used']==2
        assert not run_adapters(root,[sys.executable,str(adapter)])
        assert load(root)[1]['tickers']['T0']['attempts']==2

    def test_adapter_timeout_and_bad_json_keep_pending(self):
        tmp_path = self.tmp_path
        _,root=baseline(tmp_path,'News Title')
        pending=run_adapters(root,[sys.executable,'-c','import time;time.sleep(1)'],timeout=.02)
        assert pending
        t=load(root)[1]['tickers']['T0']
        assert t['attempts']==3 and len(t['events'])==3
        assert t['fields']['News Title']['outcome']=='PENDING'

    def test_fallback_uses_only_unfinished(self):
        tmp_path = self.tmp_path
        _,root=baseline(tmp_path,'News Title; News 2w')
        record_result(root,receipt(root))
        adapter=tmp_path/'fallback.py'
        adapter.write_text(textwrap.dedent('''
    import json,sys
    r=json.load(sys.stdin)
    assert r['fields']==['News 2w']
    print(json.dumps(dict(run_id=r['run_id'],ticker=r['ticker'],receipt_id='fallback',worker_id=r['worker_id'],observed_at='2026-10-28T00:00:00+00:00',queries=['query'],opened_urls=[],results={'News 2w':{'outcome':'NOT_FOUND','reason':'No source result'}})))
    '''))
        assert not run_adapters(root,[sys.executable,'-c','raise SystemExit(1)'],fallback=[sys.executable,str(adapter)])
        t=load(root)[1]['tickers']['T0']
        assert t['fields']['News Title']['outcome']=='FOUND'
        assert t['fallback_attempted']

    def test_no_shell_and_control_limit_and_baseline_hash(self):
        tmp_path = self.tmp_path
        _,root=baseline(tmp_path)
        with self.assertRaisesRegex(ValueError, 'argv'):run_adapters(root,'echo unsafe')
        m,_=load(root)
        control={'run_id':m['run_id'],'shard':1,'action':'launch','agent_id':'actual-agent','actual_model':'unknown'}
        for _ in range(3):
            register_control(root,control)
            register_control(root,dict(control,action='completed'))
        with self.assertRaisesRegex(ValueError, 'exhausted'):register_control(root,control)
        (root/'baseline.csv').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'hash'):load(root)

    def test_synthetic_50_ticker_218_field_process_pipeline(self):
        p,root=baseline(self.tmp_path,'News Title; News 2w; News 3w; News 4w',50)
        # Recreate a synthetic session with 18 extra requested financial fields.
        rows=list(csv.DictReader(io.StringIO(p.read_text())))
        cols=list(rows[0])
        for row in rows[32:]:row['missing_fields']+='; Revenue Surprise %'
        with p.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(rows)
        root2=self.tmp_path/'218-session'
        create_session(p,root2,CUTOFF)
        adapter=self.tmp_path/'all_synthetic.py'
        adapter.write_text("""import json,sys
r=json.load(sys.stdin)
results={f:{'outcome':'NOT_FOUND','reason':'Synthetic offline fixture, no network'} for f in r['fields']}
print(json.dumps(dict(receipt_id=r['ticker'],run_id=r['run_id'],ticker=r['ticker'],worker_id=r['worker_id'],observed_at='2026-10-28T00:00:00+00:00',queries=['synthetic fixture'],opened_urls=['https://fixture.invalid/archive'],results=results)))
""")
        self.assertFalse(run_adapters(root2,[sys.executable,str(adapter)]))
        d=export_session(root2,self.tmp_path/'218.csv')
        self.assertEqual(d['outcomes']['NOT_FOUND'],218)
        self.assertEqual(d['outcomes']['PENDING'],0)
        self.assertEqual(len(d['execution_attempts']),50)
        out=list(csv.DictReader(io.StringIO((self.tmp_path/'218.csv').read_text())))
        self.assertEqual([r['Ticker'] for r in out],[r['Ticker'] for r in rows])
        self.assertTrue(all(r['Price']=='123.00' for r in out))

    def test_existing_queue_requires_exact_baseline_and_cutoff(self):
        import hashlib
        p,root=baseline(self.tmp_path,'News Title')
        queue={'cutoff':CUTOFF,'baseline_hashes':{'extended.csv':hashlib.sha256(p.read_bytes()).hexdigest()},
               'rows':[{'ticker':'T0','missing_fields':['News Title']}]}
        root2=self.tmp_path/'from-source-queue'
        create_session(p,root2,CUTOFF,queue=queue)
        self.assertEqual(pending_work(*load(root2))[0]['fields'],['News Title'])
        queue['baseline_hashes']['extended.csv']='foreign'
        with self.assertRaisesRegex(ValueError,'mismatch'):
            create_session(p,self.tmp_path/'wrong',CUTOFF,queue=queue)

    def test_actual_bad_json_keeps_pending_and_bounded(self):
        _,root=baseline(self.tmp_path,'News Title')
        self.assertTrue(run_adapters(root,[sys.executable,'-c','print("not json")']))
        self.assertEqual(load(root)[1]['tickers']['T0']['attempts'],3)

    def test_two_controllers_cannot_own_the_same_session(self):
        import fcntl
        _,root=baseline(self.tmp_path,'News Title')
        with (root/'.adapter-lock').open('a') as handle:
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaisesRegex(ValueError,'already owns'):
                run_adapters(root,[sys.executable,'-c','print(1)'])

    def test_manifest_cannot_change_cutoff_or_assignments(self):
        _,root=baseline(self.tmp_path,'News Title')
        manifest=json.loads((root/'manifest.json').read_text())
        manifest['cutoff']='2026-11-30T23:59:59-05:00'
        (root/'manifest.json').write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError,'manifest changed'):
            load(root)

    def test_retry_can_reuse_previously_opened_source_without_extra_calls(self):
        _,root=baseline(self.tmp_path)
        record_result(root,receipt(root))
        r=receipt(root,{'Revenue Surprise %':{'outcome':'NOT_FOUND','reason':'No revenue estimate on already reviewed page'}},rid='second')
        r['queries']=[];r['opened_urls']=[]
        self.assertFalse(record_result(root,r)['rejected_fields'])
        t=load(root)[1]['tickers']['T0']
        self.assertEqual((t['queries_used'],t['opens_used']),(1,1))

    def test_stop_never_converts_unsearched_to_no_result(self):
        from screener.missing_field_runner import stop_session
        _,root=baseline(self.tmp_path,'News Title')
        end=stop_session(root)
        self.assertFalse(end['active'])
        self.assertTrue(end['pending'])
        self.assertEqual(load(root)[1]['tickers']['T0']['fields']['News Title']['outcome'],'PENDING')
        with self.assertRaisesRegex(ValueError,'[Ee]nded'):
            run_adapters(root,[sys.executable,'-c','print(1)'])

    def test_running_agent_cannot_be_duplicated_or_hidden_by_export(self):
        _,root=baseline(self.tmp_path,'News Title')
        m,_=load(root)
        control={'run_id':m['run_id'],'shard':1,'action':'launch','agent_id':'actual-agent'}
        register_control(root,control)
        with self.assertRaisesRegex(ValueError,'running'):
            register_control(root,control)
        with self.assertRaisesRegex(ValueError,'does not match'):
            register_control(root,dict(control,action='completed',agent_id='wrong'))
        record_result(root,receipt(root))
        with self.assertRaisesRegex(ValueError,'still running'):
            export_session(root,self.tmp_path/'early.csv')
        register_control(root,dict(control,action='completed'))
        self.assertTrue(export_session(root,self.tmp_path/'done.csv')['complete'])

if __name__ == '__main__':
    unittest.main()
