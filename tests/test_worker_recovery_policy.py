import pytest
from screener.parallel_research import canonical_hash, worker_recovery_actions


def setup():
    plan = {'run_id': 'R', 'shards': [{'shard_id': 'batch-01', 'rows': [
        {'ticker': 'ABC', 'missing_fields': ['News Title', 'Earnings Date']}]}]}
    plan['plan_digest'] = canonical_hash(plan)
    report = {'run_id': 'R', 'plan_digest': plan['plan_digest'], 'pending_fields': [
        {'ticker': 'ABC', 'field': 'Earnings Date', 'shard_id': 'batch-01'}]}
    state = {'run_id': 'R', 'plan_digest': plan['plan_digest'], 'run_active': True, 'workers': {}}
    return plan, report, state


def test_recovery_assigns_only_pending_fields():
    plan, report, state = setup()
    state['workers']['batch-01'] = {'launch_attempts': 1, 'worker_failures': 1}
    result = worker_recovery_actions(plan, report, state)
    assert result[0]['action'] == 'restart_pending'
    assert result[0]['rows'] == [{'ticker': 'ABC', 'missing_fields': ['Earnings Date']}]


def test_bounded_retries_and_no_duplicate_active_worker():
    plan, report, state = setup()
    for count in (3, 4):
        state['workers']['batch-01'] = {'worker_failures': count}
        assert worker_recovery_actions(plan, report, state)[0]['action'] == 'coordinator_fallback'
    state['workers']['batch-01'] = {'status': 'running', 'agent_id': 'actual-id'}
    assert worker_recovery_actions(plan, report, state)[0]['action'] == 'wait_for_event'


def test_stopped_run_never_automatically_resumes_and_foreign_run_rejected():
    plan, report, state = setup()
    state['run_active'] = False
    assert worker_recovery_actions(plan, report, state)[0]['action'] == 'stop'
    state['run_id'] = 'other'
    with pytest.raises(ValueError):
        worker_recovery_actions(plan, report, state)
