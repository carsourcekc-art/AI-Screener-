from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path

import pytest

from collectors.sec_request_limiter import SecRequestClient


INDEX = 'https://data.sec.gov/submissions/CIK0000000001.json'
DOCUMENT = 'https://www.sec.gov/Archives/edgar/data/1/000000000126000001/form4.xml'


class Clock:
    def __init__(self):
        self.now = 0.
        self.waits = []
        self.lock = Lock()

    def monotonic(self):
        with self.lock:
            return self.now

    def sleep(self, seconds):
        with self.lock:
            self.waits.append(seconds)
            self.now += seconds


def client(clock, get=None):
    http = SimpleNamespace(get=get or Mock(return_value=SimpleNamespace(ok=True)))
    return SecRequestClient(http, monotonic=clock.monotonic, sleep=clock.sleep), http


def test_shared_domains_are_spaced_and_wait_reduces_total_request_timeout():
    clock = Clock()
    gate, http = client(clock)
    gate.get(INDEX, timeout=2.)
    gate.get(DOCUMENT, timeout=2.)
    gate.get(INDEX, timeout=2.)
    assert clock.waits == [.125, .125]
    assert [call.kwargs['timeout'] for call in http.get.call_args_list] == [2., 1.875, 1.875]
    assert all(call.kwargs['allow_redirects'] is False for call in http.get.call_args_list)


def test_expired_or_unserviceable_waiter_does_not_request_or_reserve_later_slot():
    clock = Clock()
    gate, http = client(clock)
    gate.get(INDEX, timeout=2.)
    for kwargs in ({'deadline': 0.}, {'deadline': .1}, {'timeout': .1}):
        arguments = {'timeout': 2., **kwargs}
        with pytest.raises(TimeoutError):
            gate.get(INDEX, **arguments)
    assert http.get.call_count == 1
    assert clock.waits == []
    gate.get(DOCUMENT, timeout=2.)
    assert clock.waits == [.125]  # cancelled callers consumed no future slots


def test_issuer_bound_adapter_shares_gate_and_clamps_to_absolute_deadline():
    clock = Clock()
    gate, http = client(clock)
    gate.get(INDEX, timeout=2.)
    gate.with_deadline(.5).get(DOCUMENT, timeout=10.)
    assert http.get.call_args.kwargs['timeout'] == .375
    with pytest.raises(TimeoutError):
        gate.with_deadline(.15).get(INDEX, timeout=10.)
    assert http.get.call_count == 2


def test_wait_that_overshoots_absolute_deadline_never_starts_http():
    clock = Clock()
    gate, http = client(clock)
    gate.get(INDEX, timeout=2.)
    def delayed_wait(seconds):
        clock.sleep(seconds + 1.)
    gate.sleep = delayed_wait
    with pytest.raises(TimeoutError):
        gate.get(INDEX, timeout=2., deadline=.5)
    assert http.get.call_count == 1


def test_failed_network_request_consumes_one_slot_without_retry():
    clock = Clock()
    http_get = Mock(side_effect=[OSError('unavailable'), SimpleNamespace(ok=True)])
    gate, http = client(clock, http_get)
    with pytest.raises(OSError):
        gate.get(INDEX, timeout=2.)
    gate.get(DOCUMENT, timeout=2.)
    assert http.get.call_count == 2
    assert clock.waits == [.125]


def test_response_after_deadline_is_not_returned_as_usable_data():
    clock = Clock()
    def get(*args, **kwargs):
        clock.sleep(1.)
        return SimpleNamespace(ok=True)
    gate, _ = client(clock, get)
    with pytest.raises(TimeoutError):
        gate.get(INDEX, timeout=.5)


@pytest.mark.parametrize('url', ['https://example.com/', 'https://sec.gov.evil.test/',
                               'http://www.sec.gov/', 'https://www.sec.gov:444/',
                               'https://user:pass@www.sec.gov/'])
def test_non_sec_requests_cannot_enter_the_gate(url):
    clock = Clock()
    gate, http = client(clock)
    with pytest.raises(ValueError):
        gate.get(url, timeout=2.)
    http.get.assert_not_called()
    assert clock.waits == []


def test_redirects_cannot_create_unpaced_additional_requests():
    clock = Clock()
    gate, http = client(clock)
    with pytest.raises(ValueError):
        gate.get(INDEX, timeout=2., allow_redirects=True)
    http.get.assert_not_called()


@pytest.mark.parametrize('timeout', [0, -1, True, float('inf'), float('nan')])
def test_invalid_timeout_is_rejected_before_network_access(timeout):
    clock = Clock()
    gate, http = client(clock)
    with pytest.raises(ValueError):
        gate.get(INDEX, timeout=timeout)
    http.get.assert_not_called()


def test_eight_concurrent_workers_share_a_single_start_gate_without_real_sleeps():
    clock = Clock()
    starts = []
    record_lock = Lock()
    ready = Barrier(8)
    network = Barrier(8)
    def get(*args, **kwargs):
        with record_lock:
            starts.append(clock.monotonic())
        network.wait(timeout=2.)
        return SimpleNamespace(ok=True)
    gate, _ = client(clock, get)
    def worker(_):
        ready.wait(timeout=2.)
        return gate.get(INDEX, timeout=10.)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(8)))
    assert len(starts) == 8
    assert all(b - a >= .125 for a, b in zip(sorted(starts), sorted(starts)[1:]))


def test_verified_document_cache_hit_never_waits_for_network_gate(tmp_path):
    from collectors.insider_access import InsiderDocumentCache
    clock = Clock()
    xml = ('<ownershipDocument><documentType>4</documentType>'
           '<issuer><issuerCik>1</issuerCik></issuer><nonDerivativeTable/></ownershipDocument>')
    gate, http = client(clock, Mock(return_value=SimpleNamespace(ok=True, text=xml)))
    cache = InsiderDocumentCache(tmp_path, monotonic=clock.monotonic)
    args = (1, '0000000001-26-000001', 'form4.xml')
    fresh = cache.fetch(*args, http=gate.with_deadline(20.), headers={}, deadline=20.)
    assert fresh.from_cache is False
    waits = list(clock.waits)
    warm = cache.fetch(*args, http=gate.with_deadline(20.), headers={}, deadline=20.)
    assert warm.from_cache is True
    assert http.get.call_count == 1
    assert clock.waits == waits


def test_valid_real_filing_arriving_late_is_saved_before_cache_raises_timeout(tmp_path):
    from collectors.insider_access import InsiderDocumentCache
    clock = Clock()
    xml = Path('tests/fixtures/sec_form4_raw_2026-06-02.xml').read_text()
    def delayed_response(*args, **kwargs):
        clock.sleep(.6)
        assert 'retain_late_response' not in kwargs
        return SimpleNamespace(ok=True, text=xml)
    gate, http = client(clock, Mock(side_effect=delayed_response))
    cache = InsiderDocumentCache(tmp_path, monotonic=clock.monotonic)
    args = (1341439, '0001341439-26-000042', 'ownership.xml')
    with pytest.raises(TimeoutError):
        cache.fetch(*args, http=gate.with_deadline(.5, retain_late_response=True),
                    headers={}, deadline=.5, request_timeout=1.)
    assert len(list((tmp_path / 'insider_form4_documents').glob('*.json'))) == 1
    # The completed document survives; the next pass uses it without HTTP.
    warm = cache.fetch(*args, http=gate.with_deadline(20., retain_late_response=True),
                       headers={}, deadline=20., request_timeout=1.)
    assert warm.from_cache is True
    assert warm.text == xml
    assert http.get.call_count == 1
    # Retention cannot start another request after an expired issuer deadline.
    with pytest.raises(TimeoutError):
        gate.with_deadline(.5, retain_late_response=True).get(INDEX, timeout=1.)
    assert http.get.call_count == 1


def test_index_bound_adapter_still_rejects_response_arriving_after_deadline():
    clock = Clock()
    def delayed_response(*args, **kwargs):
        clock.sleep(.6)
        return SimpleNamespace(ok=True)
    gate, http = client(clock, Mock(side_effect=delayed_response))
    with pytest.raises(TimeoutError):
        gate.with_deadline(.5).get(INDEX, timeout=1.)
    assert http.get.call_count == 1


def test_invalid_late_xml_is_not_saved_even_when_retention_adapter_is_used(tmp_path):
    from collectors.insider_access import InsiderDocumentCache, InsiderDocumentError
    clock = Clock()
    def delayed_response(*args, **kwargs):
        clock.sleep(.6)
        return SimpleNamespace(ok=True, text='<html>not an ownership filing</html>')
    gate, http = client(clock, Mock(side_effect=delayed_response))
    cache = InsiderDocumentCache(tmp_path, monotonic=clock.monotonic)
    with pytest.raises(InsiderDocumentError):
        cache.fetch(1, '0000000001-26-000001', 'form4.xml',
                    http=gate.with_deadline(.5, retain_late_response=True),
                    headers={}, deadline=.5, request_timeout=1.)
    assert list((tmp_path / 'insider_form4_documents').glob('*.json')) == []
    assert http.get.call_count == 1


def paced_collector(tmp_path, clock):
    from collectors.insider_access import InsiderDocumentCache
    from test_insider_budget import RAW_XML, insider_function
    recent = {'form': ['4', '4'],
              'accessionNumber': ['0000000001-26-000001', '0000000001-26-000002'],
              'primaryDocument': ['form4.xml'] * 2, 'filingDate': ['2026-09-25'] * 2}
    index = SimpleNamespace(ok=True, json=lambda: {'filings': {'recent': recent}})
    xml = RAW_XML.replace('<ownershipDocument>',
        '<ownershipDocument><documentType>4</documentType><issuer><issuerCik>1</issuerCik></issuer>')
    fn, get = insider_function(clock.monotonic, index)
    gate = SecRequestClient(SimpleNamespace(get=get),
                            monotonic=clock.monotonic, sleep=clock.sleep)
    fn.__globals__.update({'_SEC_HTTP': gate,
                          '_insider_document_cache': InsiderDocumentCache(tmp_path, monotonic=clock.monotonic),
                          'time': SimpleNamespace(monotonic=clock.monotonic, sleep=clock.sleep)})
    return fn, get, index, xml


def test_actual_collector_paces_index_and_two_documents_then_reuses_cached_totals(tmp_path):
    clock = Clock()
    fn, get, index, xml = paced_collector(tmp_path, clock)
    get.side_effect = [index] + [SimpleNamespace(ok=True, text=xml)] * 2
    cold = fn('TEST', 10., 1000.)
    assert get.call_count == 3
    assert cold['Insider Buy Count 180D'] == 2
    assert cold['Insider Buy Shares 180D'] == 20.
    assert cold['Insider Net Value 180D'] == 100.
    assert clock.monotonic() < 20.  # issuer deadline has not been extended
    get.reset_mock()
    get.side_effect = [index]
    warm = fn('TEST', 10., 1000.)
    assert get.call_count == 1  # index only; no ownership XML network requests
    assert '/submissions/' in get.call_args.args[0]
    for field in ('Insider Buy Count 180D', 'Insider Sell Count 180D',
                  'Insider Buy Shares 180D', 'Insider Net Value 180D',
                  'Insider Transactions % Est', 'Insider Source'):
        assert warm[field] == cold[field]


def test_actual_collector_saves_late_document_and_completes_on_next_bounded_pass(tmp_path):
    import pandas as pd
    clock = Clock()
    fn, get, index, xml = paced_collector(tmp_path, clock)
    def late_response(*args, **kwargs):
        if '/submissions/' in args[0]:
            return index
        clock.sleep(20.)
        return SimpleNamespace(ok=True, text=xml)
    get.side_effect = late_response
    partial = fn('TEST', 10., 1000.)
    assert get.call_count == 2  # index + one late response; no second XML request
    assert pd.isna(partial['Insider Buy Count 180D'])
    assert 'time budget' in partial['Insider Activity Flag']
    assert len(list((tmp_path / 'insider_form4_documents').glob('*.json'))) == 1
    get.reset_mock()
    get.side_effect = [index, SimpleNamespace(ok=True, text=xml)]
    complete = fn('TEST', 10., 1000.)
    assert get.call_count == 2  # index + only the remaining uncached document
    assert complete['Insider Buy Count 180D'] == 2
    assert complete['Insider Net Value 180D'] == 100.
    assert len(list((tmp_path / 'insider_form4_documents').glob('*.json'))) == 2
