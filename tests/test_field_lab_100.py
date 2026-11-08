import csv
import json
import shutil

import pytest

from screener import field_lab as lab
from screener import field_lab_100 as cohort


def test_frozen_cohort_preserves_saved_evidence_and_qualifies_cutoff_day():
    frozen = cohort.freeze(cohort.ROOT)
    assert len(frozen['tickers']) == len(set(frozen['tickers'])) == 100
    assert len(frozen['cases']) == 400
    assert sum(bool(row['evidence']) for row in frozen['cases']) == 273
    assert sum(len(row['evidence']) for row in frozen['cases']) == 397
    assert len(frozen['uncertain_evidence']) == 6
    assert {'MSA', 'SAIA'} <= {row['ticker'] for row in frozen['uncertain_evidence']}
    date_only = [record for row in frozen['cases'] for record in row['evidence']
                 if record.get('publication_time_status') == 'CUTOFF_DAY_TIME_UNKNOWN']
    assert all(record['published_date'] == '2026-10-30' and 'published_at_utc' not in record
               for record in date_only)


@pytest.fixture
def comparison(tmp_path):
    for file in (cohort.INPUT, cohort.SOURCE_FILE):
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(cohort.ROOT / file, tmp_path / file)
    config = json.loads((cohort.ROOT / cohort.TEMPLATE).read_text())
    config.update(test_id='fieldlab-100-20261107T000000Z', enabled=True)
    config['output_directory'] = f"outputs/field_tests/{config['test_id']}"
    path = tmp_path / 'outputs' / 'field_test_requests_100' / f"{config['test_id']}.json"
    lab._atomic_json(path, config)
    return config, path


def test_validation_rejects_billing_route_overspend_and_legacy_live_bypass(tmp_path, comparison):
    config, path = comparison
    assert cohort.validate(tmp_path, path, live=True)['test_id'] == config['test_id']
    with pytest.raises(lab.FieldLabError, match='dedicated cohort runner'):
        lab.run(path, root=tmp_path, live=True)
    config['provider_settings']['groq']['max_requests'] += 1
    lab._atomic_json(path, config)
    with pytest.raises(lab.FieldLabError, match='groq limits'):
        cohort.validate(tmp_path, path, live=True)
    config['provider_settings']['groq']['max_requests'] -= 1
    config['provider_settings']['openrouter']['model'] = 'provider/paid-model'
    lab._atomic_json(path, config)
    with pytest.raises(lab.FieldLabError, match='free model'):
        cohort.validate(tmp_path, path, live=True)


def test_combined_case_records_and_receipts_are_isolated(tmp_path, comparison, monkeypatch):
    config, path = comparison
    for name in config['providers']:
        if lab.KEY_ENV_BY_PROVIDER[name]:
            monkeypatch.delenv(lab.KEY_ENV_BY_PROVIDER[name], raising=False)
    monkeypatch.setenv('GROQ_API_KEY', 'fake-groq-credential')
    seen = set()

    class Fake:
        def __init__(self, name):
            self.name = name
            self.count = 0

        def call(self, prompt, label):
            self.count += 1
            if self.count != 1:
                return {'status': 'REQUEST_BUDGET_EXHAUSTED', 'attempts': 0}
            data = json.loads(prompt.split('\n\nEvidence JSON:\n')[1])
            values = [{'ticker': data['ticker'], 'field': window['field'],
                       'digest': 'A sourced detail [' + window['evidence'][0]['evidence_id'] + ']'}
                      for window in data['windows']]
            if self.name == 'groq':
                values[0]['digest'] = 'An unsupported response [wrong-id]'
            return {'status': 'OK', 'text': json.dumps({'digests': values}), 'attempts': 1,
                    'usage': {'http_hops': 2},
                    'details': {value['field']: {'method': 'ARTICLE_TEXT', 'fetch_status': 'OK'} for value in values}
                    if self.name != 'groq' else {}}

    def make(name, settings, directory, *, stop_on_http_error):
        assert stop_on_http_error
        assert directory.name.endswith('-' + name)
        seen.add(directory)
        return Fake(name)

    monkeypatch.setattr(lab, '_default_provider_factory', make)
    summary = cohort.run(tmp_path, path, live=True)
    assert len(seen) == 3  # Two local routes and one configured test key.
    output = tmp_path / config['output_directory']
    rows = list(csv.DictReader((output / 'results.csv').open()))
    assert len(rows) == len({(row['provider'], row['ticker'], row['field']) for row in rows}) == 3200
    assert summary['cohort_coverage']['providers']['sumy']['publisher_http_hops'] == 2
    assert summary['cohort_coverage']['providers']['groq']['chat_tickers_attempted'] == 1
    assert summary['providers']['gemini']['status_counts']['MISSING_CREDENTIAL'] == 273
    invalid = next(row for row in rows if row['status'] == 'FORMAT_INVALID_REFERENCES')
    assert invalid['digest'] == 'An unsupported response [wrong-id]'
    assert 'unsupported response' in (output / invalid['receipt']).read_text()
    assert any(row['evidence_method'] == 'ARTICLE_TEXT' for row in rows)
    assert len(json.loads((output / 'uncertain_evidence.json').read_text())) == 6
    with pytest.raises(lab.FieldLabError, match='never replayed'):
        cohort.run(tmp_path, path, live=True)
