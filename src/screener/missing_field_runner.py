"""Durable CSV research controller; no network, model, or scheduling side effects.

An optional explicit JSON subprocess adapter supplies research. ChatGPT Work can
instead submit actual-agent results through record_result. Never claim these
subprocesses are ChatGPT agents, or that accepting an adapter proves live access.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import fcntl
import uuid

APPENDED = ['Run ID', 'Research Status', 'Field Outcomes', 'Evidence', 'Run Diagnostics']
OUTCOMES = {'FOUND', 'NOT_FOUND', 'SOURCE_FAILED', 'DEFINITION_UNCLEAR', 'PENDING'}
NEWS = {'News Title': ('News Date', 'News Days Old', 0, 7),
        'News 2w': ('News 2w Date', 'News 2w Days Old', 8, 14),
        'News 3w': ('News 3w Date', 'News 3w Days Old', 15, 21),
        'News 4w': ('News 4w Date', 'News 4w Days Old', 22, 28)}
NY = ZoneInfo('America/New_York')


def now():
    return datetime.now(timezone.utc).isoformat()


def stamp(value):
    if not isinstance(value, str):
        raise ValueError('Timestamp must be an ISO string')
    value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if value.tzinfo is None:
        raise ValueError('Timestamp requires a timezone')
    return value


def mapped(field):
    return 'Revenue Surprise' if field == 'Revenue Surprise %' else field


def atomic(path, value):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix='.checkpoint-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


@contextmanager
def locked(directory):
    with (Path(directory) / '.lock').open('a') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def create_session(source, directory, cutoff, workers=5, queue=None):
    """Snapshot the entire input before any research. Refuse implicit resume."""
    cutoff = stamp(cutoff).astimezone(NY).isoformat()
    if type(workers) is not int or not 1 <= workers <= 5:
        raise ValueError('workers must be 1..5')
    raw = Path(source).read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    columns = reader.fieldnames or []
    rows = list(reader)
    if not rows or not {'Ticker', 'Company'} <= set(columns):
        raise ValueError('Baseline needs ticker and company columns')
    queue_fields = None
    if queue is not None:
        if (stamp(queue['cutoff']) != stamp(cutoff) or
                queue.get('baseline_hashes', {}).get('extended.csv') != hashlib.sha256(raw).hexdigest()):
            raise ValueError('Queue baseline/cutoff mismatch')
        queue_fields = {}
        for entry in queue.get('rows', []):
            if entry['ticker'] in queue_fields:
                raise ValueError('Duplicate ticker in saved queue')
            queue_fields[entry['ticker']] = entry['missing_fields']
        if set(queue_fields) - {r['Ticker'] for r in rows}:
            raise ValueError('Queue contains foreign tickers')
    elif 'missing_fields' not in columns:
        raise ValueError('Supply missing_fields or a hash-bound saved queue')
    if set(APPENDED) & set(columns) or len(set(columns)) != len(columns):
        raise ValueError('Use an original baseline with unique column names')
    seen = set()
    tickers = []
    for i, row in enumerate(rows):
        t = row['Ticker']
        if not t or t in seen or None in row or any(v is None for v in row.values()):
            raise ValueError('Duplicate/blank ticker or malformed CSV row')
        seen.add(t)
        fields = (queue_fields.get(t, []) if queue_fields is not None else
                  [v.strip() for v in row['missing_fields'].split(';') if v.strip()])
        if not isinstance(fields, list) or not all(isinstance(f, str) and f for f in fields):
            raise ValueError('Requested fields must be a list of nonempty strings')
        if len(fields) != len(set(fields)) or any(mapped(f) not in columns for f in fields):
            raise ValueError('Unknown or duplicate requested fields')
        if any(row[mapped(f)].strip() not in ('', 'NA') for f in fields):
            raise ValueError('Requested field already contains a baseline value')
        batch = row.get('research_batch', '')
        shard = int(batch) if batch.isdigit() and 1 <= int(batch) <= workers else i % workers + 1
        tickers.append({'ticker': t, 'company': row['Company'], 'position': i,
                        'shard': shard, 'fields': fields})
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=False)
    (root / 'baseline.csv').write_bytes(raw)
    run_id = 'research-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:10]
    manifest = {'version': 1, 'run_id': run_id, 'cutoff': cutoff,
                'baseline_sha256': hashlib.sha256(raw).hexdigest(), 'columns': columns,
                'tickers': tickers, 'workers': workers, 'max_attempts': 3,
                'query_limit': 4, 'open_limit': 5, 'started_at': now()}
    atomic(root / 'manifest.json', manifest)
    state = {'run_id': run_id, 'manifest_sha256': hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest(), 'active': True, 'ended_at': None, 'controls': [], 'workers': {str(i): {'status': 'idle', 'attempts': 0, 'agent_id': None} for i in range(1, workers + 1)}, 'tickers': {}}
    for row in tickers:
        state['tickers'][row['ticker']] = {'attempts': 0, 'queries_used': 0, 'opens_used': 0,
            'budget_exceeded': False, 'events': [],
            'fields': {f: {'outcome': 'PENDING', 'reason': 'Not researched'} for f in row['fields']}}
    atomic(root / 'checkpoint.json', state)
    return manifest


def load(directory):
    root = Path(directory)
    m, s = read(root / 'manifest.json'), read(root / 'checkpoint.json')
    if hashlib.sha256((root / 'baseline.csv').read_bytes()).hexdigest() != m['baseline_sha256']:
        raise ValueError('Immutable baseline hash changed')
    if s.get('manifest_sha256') != hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest():
        raise ValueError('Immutable manifest changed')
    if s['run_id'] != m['run_id']:
        raise ValueError('Foreign checkpoint')
    return m, s


def pending_work(m, s):
    return [dict(row, fields=[f for f in row['fields'] if s['tickers'][row['ticker']]['fields'][f]['outcome'] == 'PENDING'])
            for row in m['tickers']
            if any(s['tickers'][row['ticker']]['fields'][f]['outcome'] == 'PENDING' for f in row['fields'])]


def validate_result(field, value, envelope, cutoff):
    if not isinstance(value, dict) or value.get('outcome') not in OUTCOMES:
        raise ValueError('Unknown outcome')
    status = value['outcome']
    if status == 'PENDING':
        return
    if not str(value.get('reason', '')).strip():
        raise ValueError('Outcome needs a reason')
    if not envelope['queries'] and not envelope['opened_urls']:
        raise ValueError('Terminal outcome needs an actual search/source attempt')
    if status == 'SOURCE_FAILED' and not value.get('error'):
        raise ValueError('Source failure needs the actual error')
    if status != 'FOUND':
        return
    if value.get('value') in (None, '', 'NA'):
        raise ValueError('Found value must be populated')
    url = value.get('url', '')
    if not isinstance(url, str) or not url.startswith(('https://', 'http://')):
        raise ValueError('Found value needs a direct source URL')
    if url not in envelope['opened_urls']:
        raise ValueError('Found source must be among actually opened URLs')
    if field in NEWS:
        published = datetime.strptime(value['publication_date'], '%Y-%m-%d').date()
        age = (cutoff.astimezone(NY).date() - published).days
        if not NEWS[field][2] <= age <= NEWS[field][3]:
            raise ValueError('Publication date outside the assigned news window')
    else:
        if stamp(value['available_at']) > cutoff:
            raise ValueError('Financial/event information became available after cutoff')
        if field == 'Earnings Date':
            datetime.strptime(str(value['value']), '%Y-%m-%d')
            if value.get('confirmed') is not True:
                raise ValueError('Earnings date must be confirmed, not an estimate')
        elif not all(value.get(k) for k in ('period', 'units', 'definition')):
            raise ValueError('Financial value requires period, units and definition')
        elif value['definition'] != mapped(field):
            raise ValueError('Financial field definition mismatch')


def record_result(directory, envelope):
    """Validate each field independently, preserving successful sibling work."""
    if not isinstance(envelope, dict):
        raise ValueError('Result must be an object')
    with locked(directory):
        m, s = load(directory)
        if not s['active'] or envelope.get('run_id') != m['run_id']:
            raise ValueError('Session ended or result belongs to another run')
        ticker = envelope.get('ticker')
        if ticker not in s['tickers']:
            raise ValueError('Foreign ticker')
        receipt_id = envelope.get('receipt_id')
        if not isinstance(receipt_id, str) or not receipt_id:
            raise ValueError('Unique receipt_id is required')
        for event in s['tickers'][ticker]['events']:
            old = event.get('receipt', {})
            if old.get('receipt_id') == receipt_id:
                if old != envelope:
                    raise ValueError('Receipt ID reused with different contents')
                return event
        queries, urls = envelope.get('queries'), envelope.get('opened_urls')
        if (not isinstance(queries, list) or not isinstance(urls, list)
                or not all(isinstance(x, str) and x for x in queries + urls)):
            raise ValueError('Actual queries and page opens must be lists; include retries')
        fields = envelope.get('results')
        row = s['tickers'][ticker]
        if not isinstance(fields, dict) or set(fields) - set(row['fields']):
            raise ValueError('Foreign requested field')
        stamp(envelope['observed_at'])
        if not envelope.get('worker_id'):
            raise ValueError('Actual worker ID is required')
        row['queries_used'] += len(queries)
        row['opens_used'] += len(urls)
        row['budget_exceeded'] = row['queries_used'] > m['query_limit'] or row['opens_used'] > m['open_limit']
        event = {'recorded_at': now(), 'receipt': envelope, 'rejected_fields': {}}
        trail = dict(envelope, queries=queries + [q for e in row['events'] for q in e.get('receipt', {}).get('queries', [])],
                     opened_urls=urls + [u for e in row['events'] for u in e.get('receipt', {}).get('opened_urls', [])])
        for f, value in fields.items():
            try:
                if row['budget_exceeded']:
                    raise ValueError('Ticker search/open budget exceeded; no further requests allowed')
                if row['fields'][f]['outcome'] != 'PENDING':
                    raise ValueError('Completed field is immutable; submit only unfinished work')
                validate_result(f, value, trail, stamp(m['cutoff']))
                row['fields'][f] = dict(value, worker_id=envelope['worker_id'])
            except (ValueError, TypeError, KeyError) as exc:
                event['rejected_fields'][f] = str(exc)
        row['events'].append(event)
        atomic(Path(directory) / 'checkpoint.json', s)
        return event


def register_control(directory, event):
    """Record actual conversation controls; never infer a model or agent ID."""
    with locked(directory):
        m, s = load(directory)
        if not s['active'] or event.get('run_id') != m['run_id']:
            raise ValueError('Control belongs to an inactive/foreign session')
        if event.get('shard') not in range(1, m['workers'] + 1):
            raise ValueError('Foreign shard')
        if event.get('action') not in ('launch', 'followup', 'failed', 'completed', 'fallback'):
            raise ValueError('Unknown control action')
        worker = s['workers'][str(event['shard'])]
        if event['action'] in ('launch', 'followup'):
            if worker['status'] == 'running':
                raise ValueError('Existing agent is running; wait for its actual completion event')
            if worker['attempts'] >= 3:
                raise ValueError('Three launch/reassignment attempts exhausted; use coordinator fallback')
            worker['attempts'] += 1
            if event.get('agent_id') and not event.get('error'):
                worker.update(status='running', agent_id=event['agent_id'])
            else:
                worker.update(status='launch_failed', agent_id=None)
        elif event['action'] in ('completed', 'failed'):
            if not event.get('agent_id') or event['agent_id'] != worker['agent_id']:
                raise ValueError('Completion/failure does not match the actual assigned agent')
            worker['status'] = event['action']
        elif worker['status'] == 'running':
            raise ValueError('Cannot duplicate a running agent with coordinator fallback')
        else:
            worker['status'] = 'coordinator_fallback'
        s['controls'].append(dict(event, recorded_at=now()))
        atomic(Path(directory) / 'checkpoint.json', s)


def _call(command, request, timeout):
    if not command or not all(isinstance(x, str) and x for x in command):
        raise ValueError('Explicit worker command must be a nonempty JSON string list')
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=output, stderr=errors,
                                   start_new_session=True)
        try:
            process.communicate(json.dumps(request).encode(), timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise RuntimeError('Worker timed out; unfinished fields retained')
        if process.returncode:
            # Do not copy arbitrary provider stderr (potential credentials) to shared logs.
            raise RuntimeError(f'Worker exited {process.returncode}; unfinished fields retained')
        if output.tell() > 1_000_000:
            raise RuntimeError('Worker result exceeds 1 MB')
        output.seek(0)
        value = json.loads(output.read().decode('utf-8'))
        if not isinstance(value, dict):
            raise ValueError('Worker result must be a JSON object')
        return value


def _run_adapters(directory, command, timeout=180, fallback=None):
    """Execute at most five adapters, checkpointing each ticker and pending retry.

    Explicitly configured adapters own provider access and receipt accuracy.
    Nothing here provisions ChatGPT Work agents or paid API access.
    """
    if timeout <= 0:
        raise ValueError('Positive worker timeout required')
    m, s = load(directory)
    if not s['active']:
        raise ValueError('Ended sessions never auto-resume')
    def shard_work(shard):
        for assigned in [r for r in m['tickers'] if r['shard'] == shard]:
            ticker = assigned['ticker']
            for _ in range(m['max_attempts']):
                with locked(directory):
                    _, current = load(directory)
                    row = current['tickers'][ticker]
                    pending = [f for f, v in row['fields'].items() if v['outcome'] == 'PENDING']
                    if not current['active'] or not pending or row['attempts'] >= m['max_attempts'] or row['budget_exceeded']:
                        break
                    row['attempts'] += 1
                    request = {'run_id': m['run_id'], 'ticker': ticker, 'company': assigned['company'],
                               'fields': pending, 'cutoff': m['cutoff'], 'worker_id': f'adapter-shard-{shard}',
                               'remaining_queries': m['query_limit'] - row['queries_used'],
                               'remaining_opens': m['open_limit'] - row['opens_used']}
                    atomic(Path(directory) / 'checkpoint.json', current)
                try:
                    result = _call(command, request, timeout)
                    if result.get('ticker') != ticker:
                        raise ValueError('Adapter returned another ticker')
                    record_result(directory, result)
                except (ValueError, RuntimeError, OSError, KeyError) as exc:
                    with locked(directory):
                        _, current = load(directory)
                        current['tickers'][ticker]['events'].append({'recorded_at': now(), 'execution_error': str(exc)})
                        atomic(Path(directory) / 'checkpoint.json', current)
    with ThreadPoolExecutor(max_workers=m['workers']) as pool:
        list(pool.map(shard_work, range(1, m['workers'] + 1)))
    # A separate fallback is permitted only for pending fields, never a whole restart.
    if fallback:
        for row in pending_work(*load(directory)):
            with locked(directory):
                _, current = load(directory)
                t = current['tickers'][row['ticker']]
                if t.get('fallback_attempted') or t['budget_exceeded']:
                    continue
                t['fallback_attempted'] = True
                request = {'run_id': m['run_id'], 'ticker': row['ticker'], 'company': row['company'],
                    'fields': row['fields'], 'cutoff': m['cutoff'], 'worker_id': 'coordinator-fallback',
                    'remaining_queries': m['query_limit'] - t['queries_used'],
                    'remaining_opens': m['open_limit'] - t['opens_used']}
                atomic(Path(directory) / 'checkpoint.json', current)
            try:
                result = _call(fallback, request, timeout)
                if result.get('ticker') != row['ticker']:
                    raise ValueError('Fallback returned another ticker')
                record_result(directory, result)
            except (ValueError, RuntimeError, OSError, KeyError) as exc:
                with locked(directory):
                    _, current = load(directory)
                    current['tickers'][row['ticker']]['events'].append({'recorded_at': now(), 'execution_error': str(exc)})
                    atomic(Path(directory) / 'checkpoint.json', current)
    return pending_work(*load(directory))


def run_adapters(directory, command, timeout=180, fallback=None):
    for argv in (command, fallback):
        if argv is not None and (not isinstance(argv, list) or not argv or
                not all(isinstance(x, str) and x for x in argv)):
            raise ValueError('Worker commands must be nonempty JSON argv lists')
    with (Path(directory) / '.adapter-lock').open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('A controller already owns this session') from exc
        return _run_adapters(directory, command, timeout, fallback)


def stop_session(directory):
    with locked(directory):
        m, s = load(directory)
        s.update(active=False, ended_at=s['ended_at'] or now())
        atomic(Path(directory) / 'checkpoint.json', s)
        return {'run_id': m['run_id'], 'active': False, 'pending': pending_work(m, s)}


def export_session(directory, destination, allow_partial=False):
    with locked(directory):
        m, s = load(directory)
        pending = pending_work(m, s)
        if any(w['status'] == 'running' for w in s['workers'].values()) and not allow_partial:
            raise ValueError('Workers still running; wait for actual completion events')
        if pending and not allow_partial:
            raise ValueError('INCOMPLETE: pending fields remain; inspect next work before exporting')
        if Path(destination).resolve() == (Path(directory) / 'baseline.csv').resolve():
            raise ValueError('Never overwrite the baseline')
        rows = list(csv.DictReader(io.StringIO((Path(directory) / 'baseline.csv').read_bytes().decode('utf-8-sig'))))
        counts = {x: 0 for x in sorted(OUTCOMES)}
        diagnostics = {'run_id': m['run_id'], 'start_time': m['started_at'], 'exported_at': now(),
            'worker_state': s['workers'], 'end_time': s['ended_at'] or (now() if not pending else None), 'complete': not pending, 'controls': s['controls'],
            'actual_models': 'unknown unless recorded in controls', 'pending': pending,
            'source_counts_basis': 'worker-reported receipts; execution errors are separately recorded',
            'execution_attempts': {t: v['attempts'] for t, v in s['tickers'].items()}}
        for row in rows:
            t = s['tickers'][row['Ticker']]
            for field, v in t['fields'].items():
                counts[v['outcome']] += 1
                target = mapped(field)
                if row[target] not in ('', 'NA'):
                    continue
                if v['outcome'] == 'FOUND':
                    row[target] = str(v['value'])
                    if field in NEWS:
                        date_col, age_col, _, _ = NEWS[field]
                        date = datetime.strptime(v['publication_date'], '%Y-%m-%d').date()
                        if not row.get(date_col): row[date_col] = date.strftime('%m/%d/%y')
                        if not row.get(age_col): row[age_col] = str((stamp(m['cutoff']).astimezone(NY).date() - date).days) + 'd'
                elif v['outcome'] != 'PENDING':
                    row[target] = 'NA'
            row.update({'Run ID': m['run_id'], 'Research Status': 'INCOMPLETE' if pending else 'COMPLETE',
                'Field Outcomes': json.dumps(t['fields'], ensure_ascii=False),
                'Evidence': json.dumps(t['events'], ensure_ascii=False), 'Run Diagnostics': ''})
        diagnostics['outcomes'] = counts
        diagnostics['search_counts'] = {t: {'queries': v['queries_used'], 'opens': v['opens_used']} for t, v in s['tickers'].items()}
        rows[0]['Run Diagnostics'] = json.dumps(diagnostics, ensure_ascii=False)
        columns = m['columns'] + [c for names in NEWS.values() for c in names[:2] if c not in m['columns']] + APPENDED
        # Exclusive write prevents silently replacing a prior reviewed result.
        with Path(destination).open('x', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=columns)
            w.writeheader()
            w.writerows(rows)
        if not pending:
            s.update(active=False, ended_at=diagnostics['end_time'])
            atomic(Path(directory) / 'checkpoint.json', s)
        return diagnostics
