from types import SimpleNamespace
from unittest.mock import Mock

from scripts.verify_sec_access import probe_sec_access


def index(cik):
    return SimpleNamespace(ok=True, status_code=200, json=lambda: {
        'cik': cik, 'filings': {'recent': {key: [] for key in
            ('form', 'accessionNumber', 'primaryDocument', 'filingDate')}}})


def test_exactly_three_bounded_probes_identify_each_access_surface():
    xml = ('<ownershipDocument><documentType>4</documentType>'
           '<issuer><issuerCik>1611115</issuerCik></issuer>'
           '<nonDerivativeTable/></ownershipDocument>')
    http = SimpleNamespace(get=Mock(side_effect=[index(903651), index(1611115),
                SimpleNamespace(ok=True, status_code=200, text=xml)]))
    result = probe_sec_access(http=http, monotonic=lambda: 1.)
    assert http.get.call_count == 3
    assert [row['result'] for row in result['probes']] == [
        'verified_index', 'verified_index', 'verified_xml']
    assert all(call.kwargs['timeout'] == 6. for call in http.get.call_args_list)
    assert result['diagnostic_only'] is True
    assert not any('data' in row or 'body' in row for row in result['probes'])


def test_blocked_index_and_invalid_html_xml_are_reported_without_raw_contents():
    http = SimpleNamespace(get=Mock(side_effect=[
        SimpleNamespace(ok=False, status_code=403),
        TimeoutError('private text'),
        SimpleNamespace(ok=True, status_code=200, text='<html>private text</html>')]))
    result = probe_sec_access(http=http, monotonic=lambda: 1.)
    assert result['probes'][0]['http_status'] == 403
    assert result['probes'][1]['error_type'] == 'TimeoutError'
    assert result['probes'][2]['result'] == 'request_or_validation_failed'
    assert 'private text' not in str(result)


def test_one_deadline_keeps_later_probes_from_issuing_requests():
    clock = iter([0., 0., 19., 19., 21., 21.])
    http = SimpleNamespace(get=Mock(side_effect=[index(903651), index(1611115)]))
    result = probe_sec_access(http=http, monotonic=lambda: next(clock))
    assert http.get.call_count == 2
    assert [call.kwargs['timeout'] for call in http.get.call_args_list] == [6., 1.]
    assert result['probes'][2]['result'] == 'budget_exhausted'


def test_wrong_issuer_or_incomplete_index_is_never_marked_verified():
    http = SimpleNamespace(get=Mock(side_effect=[index(1),
        SimpleNamespace(ok=True, status_code=200, json=lambda: {'cik': 1611115}),
        SimpleNamespace(ok=False, status_code=429)]))
    result = probe_sec_access(http=http, monotonic=lambda: 1.)
    assert [row['result'] for row in result['probes']] == [
        'invalid_index', 'invalid_index', 'http_failed']
