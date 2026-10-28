import base64
import io
import json
import os
from pathlib import Path
import sys
import subprocess
import threading
import time

import pytest
import requests

from screener.source_runtime import (BoundedHttpClient, RequestsStopped,
                                    SourceRuntimeError, SourceWallTimeout)
import screener.source_runtime as runtime


def worker(tmp_path, code):
    script = tmp_path / 'worker.py'
    script.write_text(code)
    return [sys.executable, str(script)]


def response_worker(tmp_path, status=200, body=b'{"value": 4}', extra=''):
    return worker(tmp_path, 'import json,sys\n'
                  'data=json.load(sys.stdin)\n' + extra + '\n'
                  'print(json.dumps(' + repr({'status_code': status, 'url': 'https://example.com/result',
                                             'headers': {'Content-Type': 'application/json'},
                                             'encoding': 'utf-8',
                                             'body': base64.b64encode(body).decode()}) + '))\n')


def client(tmp_path, **options):
    return BoundedHttpClient(min_interval_seconds=0, **options)


def hanging_tree_worker(tmp_path, seconds=10):
    """Record /proc identities inside each process, not namespace PID aliases.

    Some hosted runners mount /proc from an outer PID namespace. os.getpid()
    then names a different /proc entry; inspecting that entry can falsely claim
    an unrelated service survived. Start ticks also protect against PID reuse.
    """
    pidfile = tmp_path / 'tree.json'
    childfile = tmp_path / 'child.json'
    record = ("stat=Path('/proc/self/stat').read_text().split(); "
              "identity={'pid':os.getpid(),'proc_pid':int(stat[0]),'start_ticks':stat[21]}; ")
    child_code = ('import json,os,time; from pathlib import Path; ' + record +
                  f'Path({str(childfile)!r}).write_text(json.dumps(identity)); time.sleep({seconds})')
    command = worker(tmp_path, 'import json,os,subprocess,sys,time\nfrom pathlib import Path\n'
                     'json.load(sys.stdin)\n' + record + '\n'
                     f'child=subprocess.Popen([sys.executable,"-c",{child_code!r}])\n'
                     f'childfile=Path({str(childfile)!r})\n'
                     'while not childfile.exists(): time.sleep(.005)\n'
                     f'Path({str(pidfile)!r}).write_text(json.dumps([identity,json.loads(childfile.read_text())]))\n'
                     f'time.sleep({seconds})\n')
    return command, pidfile


def assert_process_terminated(identity, wait_seconds=1):
    status = Path(f'/proc/{identity["proc_pid"]}/stat')
    until = time.monotonic() + wait_seconds
    while status.exists():
        try:
            fields = status.read_text().split()
        except (FileNotFoundError, ProcessLookupError):
            return
        if fields[21] != identity['start_ticks'] or fields[2] == 'Z':
            return
        if time.monotonic() >= until:
            pytest.fail(f'Worker process remained alive: namespace PID {identity["pid"]}, '
                        f'proc PID {identity["proc_pid"]}, state {fields[2]}')
        time.sleep(.01)


def test_requests_compatible_response_and_request_limit(tmp_path):
    http = client(tmp_path, request_limit=1, _worker_command=response_worker(tmp_path))
    response = http.get('https://example.com', timeout=2, stream=True)
    assert isinstance(response, requests.Response)
    assert response.ok and response.status_code == 200
    assert response.json() == {'value': 4}
    assert response.text == '{"value": 4}'
    response.raise_for_status()
    with pytest.raises(RequestsStopped, match='budget'):
        http.get('https://example.com')
    assert http.report()['requests'] == 1


def test_429_is_truthful_response_then_source_circuit_stops(tmp_path):
    seen = []
    http = client(tmp_path, progress=seen.append,
                  _worker_command=response_worker(tmp_path, status=429))
    response = http.get('https://example.com')
    assert not response.ok and response.status_code == 429
    with pytest.raises(requests.HTTPError):
        response.raise_for_status()
    with pytest.raises(RequestsStopped, match='circuit'):
        http.get('https://example.com')
    # A different source is not stopped by another host's rate limit.
    assert http.get('https://another-example.com').status_code == 429
    assert http.report()['requests'] == 2
    assert seen[-1]['http_errors'] == 2
    assert 'url' not in seen[-1]


def test_repeated_failures_stop_and_success_resets(tmp_path):
    http = client(tmp_path, failure_threshold=2,
                  _worker_command=response_worker(tmp_path, status=503))
    assert http.get('https://example.com').status_code == 503
    http._command = response_worker(tmp_path, status=200)
    assert http.get('https://example.com').ok
    http._command = response_worker(tmp_path, status=503)
    assert http.get('https://example.com').status_code == 503
    assert http.get('https://example.com').status_code == 503
    with pytest.raises(RequestsStopped):
        http.get('https://example.com')
    assert http.report()['requests'] == 4


@pytest.mark.skipif(os.name != 'posix', reason='process group behavior is Linux-specific')
@pytest.mark.parametrize('attempt', range(3))
def test_hanging_worker_and_descendant_are_killed(tmp_path, attempt):
    command, pidfile = hanging_tree_worker(tmp_path, seconds=60)
    http = client(tmp_path, _worker_command=command)
    started = time.monotonic()
    with pytest.raises(SourceWallTimeout):
        # Guard/helper/interpreter startup must finish before testing cleanup.
        # A 300ms deadline occasionally killed the fixture before its PID record.
        http.get('https://example.com', timeout=1.5)
    assert time.monotonic() - started < 3
    assert http.report()['timeouts'] == 1
    for identity in json.loads(pidfile.read_text()):
        assert_process_terminated(identity)


def test_expired_deadline_and_pacing_wait_do_not_start_worker(tmp_path):
    marker = tmp_path / 'started'
    http = BoundedHttpClient(min_interval_seconds=1,
                             _worker_command=response_worker(tmp_path, extra=f'open({str(marker)!r},"a").write("x")'))
    http.deadline = time.monotonic() - 1
    with pytest.raises(RequestsStopped, match='deadline'):
        http.get('https://example.com')
    assert not marker.exists() and http.report()['requests'] == 0
    http.deadline = time.monotonic() + 4
    assert http.get('https://example.com', timeout=2).ok
    with pytest.raises(RequestsStopped, match='deadline'):
        http.get('https://example.com', timeout=.01)
    assert marker.read_text() == 'x' and http.report()['requests'] == 1


def test_threads_share_request_reservations(tmp_path):
    http = client(tmp_path, request_limit=2, _worker_command=response_worker(tmp_path))
    outcomes = []
    def call():
        try:
            outcomes.append(http.get('https://example.com').status_code)
        except RequestsStopped:
            outcomes.append('stopped')
    threads = [threading.Thread(target=call) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=3)
        assert not thread.is_alive()
    assert outcomes.count(200) == 2 and outcomes.count('stopped') == 6
    assert http.report()['requests'] == 2


def test_body_cap_and_worker_errors_are_not_empty_success(tmp_path):
    http = client(tmp_path, max_body_bytes=3, _worker_command=response_worker(tmp_path, body=b'oversized'))
    with pytest.raises(SourceRuntimeError):
        http.get('https://example.com')
    assert http.report()['worker_errors'] == 1
    http._command = worker(tmp_path, 'import sys\nprint("not json")\nsys.exit(2)\n')
    with pytest.raises(SourceRuntimeError):
        http.get('https://example.com')
    assert http.report()['completed'] == 0


def test_redirects_are_explicit_and_each_hop_counted(tmp_path):
    command = worker(tmp_path, 'import json,sys\n'
                     'data=json.load(sys.stdin)\n'
                     'redirect=data["url"].endswith("/first")\n'
                     'print(json.dumps({"status_code":302 if redirect else 200,"url":data["url"],'
                     '"headers":{"Location":"/last"} if redirect else {},"encoding":"utf-8","body":""}))\n')
    http = client(tmp_path, _worker_command=command)
    assert http.get('https://example.com/first').status_code == 302
    assert http.report()['requests'] == 1
    assert http.get('https://example.com/first', allow_redirects=True).status_code == 200
    assert http.report()['requests'] == 3


@pytest.mark.parametrize('url', ['file:///tmp/anything', 'http://127.0.0.1',
                               'http://10.1.2.3', 'https://user:password@example.com'])
def test_private_urls_and_credentials_rejected_before_worker(tmp_path, url):
    http = client(tmp_path, _worker_command=response_worker(tmp_path))
    with pytest.raises(ValueError):
        http.get(url)
    assert http.report()['requests'] == 0


@pytest.mark.parametrize('cap,status,expected', [(20, 503, 0), (3, 200, 1)])
def test_actual_worker_streaming_cap_and_status_are_preserved(monkeypatch, cap, status, expected):
    calls = []
    class Response:
        status_code = status
        url = 'https://example.com'
        headers = {'Content-Type': 'text/plain'}
        encoding = 'utf-8'
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def iter_content(self, chunk_size):
            assert chunk_size == 65536
            yield b'first'
            yield b'second'
    def get(url, **options):
        calls.append(options)
        return Response()
    monkeypatch.setattr(runtime.requests, 'get', get)
    monkeypatch.setattr(runtime.requests.utils, 'get_environ_proxies', lambda url: {})
    monkeypatch.setattr(runtime.socket, 'getaddrinfo', lambda *a, **k: [(2, 1, 6, '', ('93.184.215.14', 443))])
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps({'url': 'https://example.com', 'headers': {},
                                                           'timeout': 1, 'max_body_bytes': cap})))
    output = io.StringIO()
    monkeypatch.setattr(sys, 'stdout', output)
    assert runtime._worker() == expected
    result = json.loads(output.getvalue())
    assert len(calls) == 1 and calls[0]['allow_redirects'] is False and calls[0]['stream'] is True
    if expected == 0:
        assert result['status_code'] == 503
        assert base64.b64decode(result['body']) == b'firstsecond'
    else:
        assert result == {'error': 'source_worker_failure'}


def test_worker_rejects_private_dns_before_http(monkeypatch):
    monkeypatch.setattr(runtime.requests.utils, 'get_environ_proxies', lambda url: {})
    monkeypatch.setattr(runtime.socket, 'getaddrinfo', lambda *a, **k: [(2, 1, 6, '', ('127.0.0.1', 443))])
    def no_http(*args, **kwargs):
        pytest.fail('Private DNS must be rejected before HTTP')
    monkeypatch.setattr(runtime.requests, 'get', no_http)
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps({'url': 'https://example.com', 'headers': {},
                                                           'timeout': 1, 'max_body_bytes': 100})))
    output = io.StringIO()
    monkeypatch.setattr(sys, 'stdout', output)
    assert runtime._worker() == 1
    assert json.loads(output.getvalue()) == {'error': 'source_worker_failure'}


def test_standard_proxy_can_resolve_destination_without_local_dns(monkeypatch):
    def unavailable_dns(*args, **kwargs):
        pytest.fail('Proxied destination must not require local target DNS')
    monkeypatch.setattr(runtime.socket, 'getaddrinfo', unavailable_dns)
    monkeypatch.setattr(runtime.requests.utils, 'get_environ_proxies', lambda url: {'https': 'http://proxy.example'})
    class Response:
        status_code = 200
        url = 'https://example.com'
        headers = {}
        encoding = 'utf-8'
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def iter_content(self, **kwargs): yield b'proxied article'
    monkeypatch.setattr(runtime.requests, 'get', lambda *a, **k: Response())
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps({'url': 'https://example.com', 'headers': {},
                                                           'timeout': 1, 'max_body_bytes': 100})))
    output = io.StringIO()
    monkeypatch.setattr(sys, 'stdout', output)
    assert runtime._worker() == 0
    assert base64.b64decode(json.loads(output.getvalue())['body']) == b'proxied article'


def test_absolute_production_worker_entry_imports_and_returns_response(tmp_path, monkeypatch):
    # Actual default command, imports, process guard, stdin/stdout envelope and
    # requests.Response reconstruction. Only transport is an isolated fixture.
    # Importing calendar inside that fixture catches package/stdlib shadowing.
    (tmp_path / 'requests.py').write_text('''
import calendar, socket
assert hasattr(calendar, 'day_abbr')
class RequestException(Exception): pass
class Timeout(RequestException): pass
class utils:
    get_environ_proxies = staticmethod(lambda url: {})
    select_proxy = staticmethod(lambda url, proxies: None)
socket.getaddrinfo = lambda *a, **k: [(2,1,6,'',('93.184.215.14',443))]
class Response:
    status_code = 503
    url = 'https://example.com'
    headers = {'Content-Type': 'text/plain'}
    encoding = 'utf-8'
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def iter_content(self,chunk_size): yield b'upstream unavailable'
def get(url,**kwargs):
    assert kwargs['allow_redirects'] is False
    assert kwargs['stream'] is True
    return Response()
''')
    monkeypatch.setenv('PYTHONPATH', str(tmp_path) + os.pathsep + os.environ.get('PYTHONPATH', ''))
    http = client(tmp_path)
    response = http.get('https://example.com', timeout=2)
    assert response.status_code == 503 and response.text == 'upstream unavailable'
    assert http.report()['completed'] == 1 and http.report()['worker_errors'] == 0


@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='Linux parent death signal')
def test_supervisor_kills_nested_worker_and_its_descendant(tmp_path):
    from screener.collection_supervisor import run_supervised
    command, pidfile = hanging_tree_worker(tmp_path)
    code = ('from screener.source_runtime import BoundedHttpClient; '
            f'http=BoundedHttpClient(_worker_command={command!r}); '
            'http.get("https://example.com",timeout=8)')
    started = time.monotonic()
    with pytest.raises(TimeoutError, match='total time'):
        run_supervised([sys.executable, '-u', '-c', code], deadline_seconds=1,
                       stall_seconds=2, heartbeat_seconds=.1)
    assert time.monotonic() - started < 3
    for identity in json.loads(pidfile.read_text()):
        assert_process_terminated(identity)


def test_cleanup_assertion_detects_a_genuinely_live_process(tmp_path):
    marker = tmp_path / 'live_identity.json'
    code = ('import json,os,time; from pathlib import Path; '
            "stat=Path('/proc/self/stat').read_text().split(); "
            f'Path({str(marker)!r}).write_text(json.dumps({{"pid":os.getpid(),"proc_pid":int(stat[0]),"start_ticks":stat[21]}})); '
            'time.sleep(5)')
    process = subprocess.Popen([sys.executable, '-c', code])
    try:
        until = time.monotonic() + 1
        while not marker.exists() and time.monotonic() < until:
            time.sleep(.01)
        identity = json.loads(marker.read_text())
        with pytest.raises(pytest.fail.Exception, match='remained alive'):
            assert_process_terminated(identity, wait_seconds=.03)
    finally:
        process.kill()
        process.wait(timeout=2)
    assert_process_terminated(identity)



def test_authenticated_post_uses_same_bounded_worker_without_network(tmp_path):
    command = response_worker(tmp_path, extra="assert data['method']=='POST'\nassert data['json']=={'query':'issuer news'}")
    http = client(tmp_path, _worker_command=command)
    response = http.post('https://example.com/search', json={'query': 'issuer news'},
                         headers={'Authorization': 'Bearer secret'})
    assert response.json() == {'value': 4}
    assert http.report()['requests'] == 1
    assert 'secret' not in json.dumps(http.report())
    with pytest.raises(ValueError, match='redirects'):
        http.post('https://example.com/search', json={}, allow_redirects=True)
