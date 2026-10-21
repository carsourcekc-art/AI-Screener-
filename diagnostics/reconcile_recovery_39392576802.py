"""Reconcile actual recovery work without replacing immutable source CSVs."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from screener.chatgpt_supplement import normalize_evidence_schema, reviewed_item, timestamp

RUN = ROOT / 'outputs/research/2026-10-19/39392576802'
REC = RUN / 'chatgpt/news_coverage_repair'

def read(path):
    return json.loads(path.read_text())

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')

def pair(item):
    return item['ticker'], ('News Title' if item['kind'] == 'news' else
                            'Earnings Date' if item['kind'] == 'earnings_date' else item['field'])

def receipt_entries(checkpoints):
    """Normalize recorded calls, preserving batch-reference and clock limits."""
    result = []
    for ck in checkpoints:
        by_ticker = {a['ticker']: a for a in ck['attempts']}
        for index, raw in enumerate(ck.get('source_checks', [])):
            refs = raw.get('refs') or raw.get('citation_refs') or []
            if not refs:
                continue
            queries = raw.get('queries') or ([raw['query']] if raw.get('query') else [])
            for ticker, attempt in by_ticker.items():
                matched = [q for q in queries if q in attempt.get('queries', [])]
                if raw.get('ticker') == ticker and queries:
                    matched = queries
                for number, query in enumerate(matched if any(('search' in r or 'news' in r) for r in refs) else []):
                    result.append({'check_id': f"{ck['shard_id']}-{index}-q{number}-{ticker}",
                                   'ticker': ticker, 'field': attempt['field'],
                                   'tool_name': raw.get('tool') or 'mcp__codex_apps__search_service_web_run',
                                   'action': 'search', 'route': 'broad_web', 'individual': True,
                                   'query': query, 'status': 'success',
                                   'receipt_ref': ','.join(refs), 'receipt_scope': 'actual returned batch references; per-result mapping retained in raw ledger',
                                   'observation_time_status': 'unknown_actual_call_time',
                                   'recorded_at_utc': attempt['checked_at_utc'],
                                   'clock_semantics': 'worker_review_time_not_fetch_time', 'findings': []})
            url = raw.get('url')
            if isinstance(url, list) and len(url) == 1 and isinstance(url[0], str):
                url = url[0]
            ticker = raw.get('ticker')
            if url and ticker in by_ticker and ('open' in str(raw.get('status', '')).lower()
                                                or 'open' in str(raw.get('action') or raw.get('operation') or '').lower()):
                attempt = by_ticker[ticker]
                state = str(raw.get('status', '')).lower()
                status = 'restricted' if any(x in state for x in ('403', 'blocked', 'restricted')) else 'error' if raw.get('raw_error') or 'error' in state else 'success'
                result.append({'check_id': f"{ck['shard_id']}-{index}-open-{ticker}",
                               'ticker': ticker, 'field': attempt['field'],
                               'tool_name': raw.get('tool') or 'mcp__codex_apps__search_service_web_run',
                               'action': 'open', 'route': 'sec' if 'sec.gov/' in url else 'issuer',
                               'url': url, 'status': status, 'receipt_ref': ','.join(refs),
                               'observation_time_status': 'unknown_actual_call_time',
                               'recorded_at_utc': attempt['checked_at_utc'],
                               'clock_semantics': 'worker_review_time_not_fetch_time',
                               'error': raw.get('raw_error'), 'findings': [],
                               'observed_note': raw.get('short_factual_response') or raw.get('response') or ''})
    return result

def earnings_checkpoint(raw):
    """Adapt actual worker nesting; preserve supplied dates and source receipts."""
    ck = deepcopy(raw)
    candidates, checks = [], list(ck.get('source_checks', []))
    for entry in ck['attempts']:
        if 'queries' not in entry and 'actualqueries' in entry:
            entry['queries'] = entry['actualqueries']
        for check in entry.get('source_checks', []):
            checks.append(dict(check, ticker=entry['ticker']))
        for item in entry.get('items', []):
            candidates.append(dict(item, ticker=entry['ticker']))
        if isinstance(entry.get('evidence'), dict):
            candidates.append(dict(entry['evidence'], ticker=entry['ticker']))
    for item in ck.get('items', []):
        if 'ticker' in item:
            candidates.append(dict(item.get('evidence', item), ticker=item['ticker']))
    by_key = {}
    for item in candidates:
        if not item.get('reviewed_by'):
            item['reviewed_by'] = item.get('actual_reviewer') or item.get('reviewer') or ck.get('model')
        if item.get('published_date'):
            try:
                item['published_date'] = datetime.strptime(item['published_date'], '%B %d, %Y').date().isoformat()
            except ValueError:
                pass
        by_key[item['ticker'], item.get('value')] = item
    ck['items'], ck['source_checks'] = list(by_key.values()), checks
    return ck

def main():
    log = read(RUN / 'chatgpt/research_log.json')
    evidence = read(RUN / 'chatgpt/approved_evidence.json')
    queue = read(RUN / 'chatgpt_work_queue.json')
    attempts = {(a['ticker'], a['field']): a for a in log['attempts']}
    required = {(r['ticker'], f) for r in queue['rows'] for f in r['missing_fields']}
    plan = read(REC / 'plan.json')
    reviews = read(REC / 'candidate_review.json')['items']
    reviewed = {(r['ticker'], r['kind']): r for r in reviews}
    items = {pair(i): i for i in evidence['items']}
    candidates, rejected, raw_checks, rechecked = [], [], [], set()
    history, checkpoints = [], []
    end, start = timestamp(evidence['cutoff']), timestamp(evidence['news_window_start'])
    for shard in plan['shards']:
        ck = read(REC / shard['shard_id'] / 'checkpoint.json')
        checkpoints.append(ck)
        allowed = {r['ticker'] for r in shard['rows']}
        seen = set()
        for check in ck.get('source_checks', []):
            raw_checks.append(dict(deepcopy(check), shard_id=shard['shard_id'],
                                   worker_review_time=ck.get('checked_at_utc')))
        for entry in ck['attempts']:
            key = entry['ticker'], entry['field']
            if entry['ticker'] not in allowed or entry['field'] != 'News Title' or key in seen:
                raise ValueError('Unknown, foreign or duplicate recovery attempt')
            seen.add(key)
            timestamp(entry['checked_at_utc'])
            history.append({'key': list(key), 'previous': deepcopy(attempts[key])})
            entry = deepcopy(entry)
            entry['retry_after_repair_completed'] = True
            entry['audit_requires_retry'] = False
            entry['retry_required'] = False
            entry['repair_basis'] = 'Actual company searches after restoring broad discovery; raw worker receipts retained.'
            attempts[key] = entry
            rechecked.add(key)
        for candidate in ck.get('items', []) + ck.get('additional_items', []):
            candidate = deepcopy(candidate)
            if not candidate.get('reviewed_by') and candidate.get('actual_reviewer'):
                candidate['reviewed_by'] = candidate['actual_reviewer']
            # These news-only worker files define items as news candidates.
            kind = 'earnings_date' if candidate.get('field') == 'Earnings Date' else candidate.get('kind', 'news')
            candidate['kind'] = kind
            review = reviewed.get((candidate['ticker'], kind))
            if review:
                if review['result'] != 'verified':
                    rejected.append({'candidate': candidate, 'reason': review.get('evidence'), 'review': review})
                    continue
                candidate.update(review.get('supported_schema_patch', {}))
                candidate['kind'] = kind
                # A review can make a more precise, explicitly supported choice.
                if 'date_precision' in review.get('supported_schema_patch', {}):
                    candidate['publication_precision'] = review['supported_schema_patch']['date_precision']
                candidate['url'] = review.get('url', candidate['url'])
                candidate['publication_evidence'] += '; Independent review: ' + review['evidence']
                candidate['recovery_review_refs'] = review.get('actual_refs', [])
            try:
                candidate, repairs = normalize_evidence_schema(candidate)
                key = pair(candidate)
                if key not in required or candidate['ticker'] not in allowed:
                    raise ValueError('Candidate is outside assigned queued fields')
                reviewed_item(candidate, end, start)
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                rejected.append({'candidate': candidate, 'reason': str(exc)})
                continue
            candidates.append({'key': list(key), 'schema_repairs': repairs})
            items[key] = candidate
            if key not in rechecked:
                history.append({'key': list(key), 'previous': deepcopy(attempts[key])})
            attempts[key] = dict(attempts[key], outcome='verified',
                                 checked_at_utc=candidate['checked_at_utc'],
                                 sources_checked=[candidate['url']],
                                 reason='Source-reviewed missing field recovered; importer remains authoritative.',
                                 audit_requires_retry=False, retry_required=False,
                                 retry_after_repair_completed=True)
    earnings_rechecked = set()
    earnings_plan_path = REC / 'earnings_plan.json'
    if earnings_plan_path.exists():
        for shard in read(earnings_plan_path)['shards']:
            checkpoint = REC / shard['shard_id'] / 'checkpoint.json'
            if not checkpoint.exists():
                continue
            ck = earnings_checkpoint(read(checkpoint))
            checkpoints.append(ck)
            allowed = {r['ticker'] for r in shard['rows']}
            raw_checks.extend(dict(deepcopy(c), shard_id=shard['shard_id']) for c in ck.get('source_checks', []))
            seen = set()
            for entry in ck['attempts']:
                key = entry['ticker'], entry['field']
                if entry['ticker'] not in allowed or entry['field'] != 'Earnings Date' or key in seen:
                    raise ValueError('Foreign or duplicate earnings attempt')
                seen.add(key)
                timestamp(entry['checked_at_utc'])
                history.append({'key': list(key), 'previous': deepcopy(attempts[key])})
                attempts[key] = dict(deepcopy(entry), retry_after_repair_completed=True,
                                     audit_requires_retry=False, retry_required=False)
                earnings_rechecked.add(key)
            for candidate in ck.get('items', []):
                try:
                    corrections = REC / 'coordinator_corrections.json'
                    if corrections.exists():
                        for patch in read(corrections)['items']:
                            if patch['ticker'] == candidate.get('ticker') and patch['kind'] == candidate.get('kind'):
                                candidate = dict(candidate, **patch)
                    candidate, repairs = normalize_evidence_schema(candidate)
                    key = pair(candidate)
                    if key not in earnings_rechecked or candidate['ticker'] not in allowed:
                        raise ValueError('Foreign earnings evidence')
                    reviewed_item(candidate, end, start)
                except (KeyError, TypeError, ValueError, OverflowError) as exc:
                    rejected.append({'candidate': candidate, 'reason': str(exc)})
                    continue
                items[key] = candidate
                candidates.append({'key': list(key), 'schema_repairs': repairs})
    # No verified claim survives without a valid retained item.
    for key in rechecked | earnings_rechecked:
        if attempts[key]['outcome'] == 'verified' and key not in items:
            attempts[key]['outcome'] = 'source_error'
            attempts[key]['reason'] = attempts[key].get('reason', '') + '; candidate excluded by independent date/schema review'
    # Preserve provenance of the old claims; repair wrongly undefined earnings.
    remaining_earnings = []
    company = {r['ticker']: r['company'] for r in queue['rows']}
    for key, entry in attempts.items():
        if key[1] == 'Earnings Date' and entry['outcome'] == 'unsupported_definition':
            entry['audit_requires_retry'] = True
            entry['audit_reason'] = 'Earnings Date is defined; missing confirmation requires a genuine source recheck.'
            remaining_earnings.append({'ticker': key[0], 'company': company[key[0]], 'prior_reason': entry['reason']})
    log['attempts'] = [attempts[k] for k in sorted(attempts)]
    log['model'] = 'Legacy model claims retained; 5 actual GPT-6 Luna low recovery workers plus Luna independent review; Sol coordinator/engineering.'
    log['recovery_history'] = history
    log['raw_source_checks'] = raw_checks
    log['source_checks'] = receipt_entries(checkpoints)
    plugin = read(REC / 'plugin_checks/alpha_vantage_ACI.json')
    log['source_checks'].append({'check_id': 'actual-alpha-vantage-ACI-20261021',
                                'ticker': 'ACI', 'field': 'News Title',
                                'tool_name': plugin['tool_name'], 'action': 'plugin', 'route': 'plugin',
                                'checked_at_utc': plugin['recorded_at_utc'], 'status': 'restricted',
                                'receipt_ref': 'github:db0a726a4545045211ebcd9c889ba46cd85e0baa/' + str((REC / 'plugin_checks/alpha_vantage_ACI.json').relative_to(ROOT)),
                                'error': plugin['response']['error']['message'], 'findings': []})
    for item in items.values():
        item['source_check_ids'] = [c['check_id'] for c in log['source_checks']
                                    if c.get('ticker') == item['ticker'] and c.get('field') == pair(item)[1]]
    log['coverage_policy'] = {'version': 1, 'scope': 'Existing legacy contract; actual recovery receipts added. New runs require version 2.'}
    log['recovery'] = {'news_rechecked': len(rechecked), 'news_plan_expected': sum(len(s['rows']) for s in plan['shards']),
                       'earnings_rechecked': len(earnings_rechecked),
                       'independent_whole_queue_certification': False,
                       'historical_financial_receipts': 'Unavailable; preserved claims are not fresh verification.',
                       'remaining_wrongly_undefined_earnings': len(remaining_earnings)}
    evidence['items'] = list(items.values())
    evidence['recovery_rejected_candidates'] = rejected
    write(REC / 'merged_evidence.json', evidence)
    write(REC / 'merged_research_log.json', log)
    write(REC / 'reconciliation.json', {'rechecked_news': len(rechecked), 'candidates': candidates,
                                      'rejected_candidates': rejected, 'remaining_earnings': len(remaining_earnings)})
    earnings_plan = {'run_id': '39392576802', 'cutoff': evidence['cutoff'],
                     'reason': 'Repair incorrectly unsupported Earnings Date classifications with genuine issuer checks.',
                     'shards': [{'shard_id': f'earnings-repair-{i+1}', 'rows': remaining_earnings[i::5]} for i in range(5)]}
    if not earnings_plan_path.exists():
        write(earnings_plan_path, earnings_plan)
    print(json.dumps({'news_rechecked': len(rechecked), 'evidence_items': len(items),
                      'new_candidates': len(candidates), 'rejected_candidates': len(rejected),
                      'remaining_earnings': len(remaining_earnings), 'earnings_rechecked': len(earnings_rechecked)}, indent=2))

if __name__ == '__main__':
    main()
