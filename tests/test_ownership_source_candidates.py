import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'collectors'))
from ownership_source_candidates import percentage, yahoo_major_ownership, nasdaq_ownership_candidate


def test_explicit_units_and_basis_prevent_indiscriminate_rescaling():
    assert percentage(1.085, unit='fraction', basis='shares_outstanding') == 108.5
    assert percentage('108.50%', unit='percent_string', basis='shares_outstanding') == 108.5
    assert percentage(1.085, unit='fraction', basis='float') is None
    assert percentage(1.085, unit='unspecified', basis='shares_outstanding') is None
    for value in [True, -1, float('inf'), None]:
        assert percentage(value, unit='fraction', basis='shares_outstanding') is None


def test_yahoo_float_is_not_substituted_for_share_ownership():
    record = yahoo_major_ownership({'insidersPercentHeld': .02,
        'institutionsPercentHeld': 1.085, 'institutionsFloatPercentHeld': 1.4})
    assert record['Institutional Ownership'] == 108.5
    assert record['Insider Ownership'] == 2
    assert record['report_date'] is None
    assert yahoo_major_ownership({'institutionsFloatPercentHeld': 1.4})['Institutional Ownership'] is None


def test_actual_nasdaq_mixed_period_aggregate_is_not_a_transaction_estimate():
    evidence = json.loads((ROOT / 'docs/evidence/batch15_nasdaq_ownership_2026-10-09.json').read_text())
    cvco = next(item for item in evidence if item['ticker'] == 'CVCO')
    record = nasdaq_ownership_candidate(cvco['response'])
    assert record['Institutional Ownership'] == 111.13
    assert record['observed_holder_dates'] == ['12/31/2025', '6/30/2026']
    assert record['status'] == 'MIXED_OBSERVED_REPORT_DATES'
    assert record['Institutional Transactions'] is None
