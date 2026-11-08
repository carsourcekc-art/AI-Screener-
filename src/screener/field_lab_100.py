"""Run or prepare one isolated, bounded source comparison over 100 saved tickers."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import csv
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from . import field_lab as lab

ROOT = Path(__file__).resolve().parents[2]
SOURCE_RUN = "41422503234"
SOURCE_DIR = f"outputs/research/2026-10-30/{SOURCE_RUN}"
SOURCE_FILE = f"{SOURCE_DIR}/screener.csv"
SOURCE_HASH = "564658570e1c8725368390e190c3937124b5bfba722b3296757236fd8bb76fb2"
CUTOFF = "2026-10-30T23:59:59-04:00"
INPUT = "config/field_lab/inputs/saved_20261030_100.json"
TEMPLATE = "config/field_lab/digest_100_template.json"
REQUEST = re.compile(r"outputs/field_test_requests_100/(fieldlab-100-[0-9]{8}T[0-9]{6}Z)\.json")
# Max HTTP attempts, max output tokens, max conservative reserved units, min seconds between requests.
LIMITS = {
    "nvidia": (10, 2048, 70_000, 4),
    "groq": (100, 1024, 450_000, 10),
    "gemini": (100, 1024, 450_000, 15),
    "cerebras": (10, 1024, 70_000, 4),
    "mistral": (10, 1024, 70_000, 4),
    "summarize": (20, 1024, 50_000, 2),
    "openrouter": (50, 4096, 450_000, 4),
    "github": (300, 1024, 50_000, 1),
    "sumy": (300, 1024, 50_000, 1),
}


def freeze(root: Path) -> dict:
    """Rebuild the exact input; mark date-only evidence with unknown publication time."""
    source = root / SOURCE_FILE
    if lab._sha256_file(source) != SOURCE_HASH:
        raise lab.FieldLabError("saved CSV differs from the approved historical source")
    with source.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != lab.COHORT_TICKERS or len({row['Ticker'] for row in rows}) != lab.COHORT_TICKERS:
        raise lab.FieldLabError("saved CSV does not contain exactly 100 unique tickers")
    # A stable, nonalphabetical order is shared by all sources; a small cap
    # therefore does not select a different cohort for each chat provider.
    rows.sort(key=lambda row: lab._sha256_bytes(f"{SOURCE_RUN}:{row['Ticker']}".encode()))
    cutoff = lab._parse_datetime(CUTOFF, "cutoff")
    cases, uncertain = [], []
    for row in rows:
        ticker = row['Ticker']
        for field in lab.FIELD_ADAPTERS:
            evidence = []
            seen = set()
            for record in json.loads(row[f"{field} Evidence JSON"] or "[]"):
                clean = lab._validate_evidence_record(record, ticker=ticker, field=field, cutoff=cutoff,
                                                      seen_ids=seen, allow_end_of_day_date=True)
                saved = {key: value for key, value in record.items() if key in {
                    "evidence_id", "title", "url", "source_summary", "published_at_utc", "published_date",
                    "source_method", "source", "provenance",
                }}
                if "publication_time_status" in clean:
                    saved["publication_time_status"] = clean["publication_time_status"]
                    uncertain.append({"ticker": ticker, "field": field, "evidence_id": record["evidence_id"],
                                      "status": clean["publication_time_status"]})
                evidence.append(saved)
            cases.append({"ticker": ticker, "field": field, "evidence": evidence})
    return {"version": 1, "source_run_id": SOURCE_RUN, "source_directory": SOURCE_DIR,
            "source_file": SOURCE_FILE, "source_file_sha256": SOURCE_HASH, "cutoff": CUTOFF,
            "tickers": [row['Ticker'] for row in rows], "cases": cases, "uncertain_evidence": uncertain}


def validate(root: Path, path: Path, *, live: bool = False) -> dict:
    relative = path.relative_to(root).as_posix()
    config, source_input, _, _, _ = lab._validate_config(json.loads(path.read_text()), root)
    if config.get("authorization") != lab.COHORT_AUTHORIZATION:
        raise lab.FieldLabError("expected the isolated 100 ticker comparison")
    if live:
        match = REQUEST.fullmatch(relative)
        if not match or config.get("enabled") is not True or config["test_id"] != match[1]:
            raise lab.FieldLabError("a unique enabled 100 ticker request is required")
    if any(config.get(key) != value for key, value in {
        "input_file": INPUT, "source_run_id": SOURCE_RUN, "source_directory": SOURCE_DIR, "cutoff": CUTOFF,
    }.items()):
        raise lab.FieldLabError("this comparison requires the approved saved source and cutoff")
    if set(config['providers']) != set(LIMITS) or config['fields'] != list(lab.FIELD_ADAPTERS):
        raise lab.FieldLabError("this cohort requires every named source and all four digest windows")
    if config.get("retry_cases") or config.get("retry_reason"):
        raise lab.FieldLabError("cohort comparisons do not replay provider calls")
    if lab._sha256_file(source_input) != config['input_sha256'] or json.loads(source_input.read_text()) != freeze(root):
        raise lab.FieldLabError("frozen cohort does not match the approved historical evidence")
    for provider, settings in config['provider_settings'].items():
        requests, tokens, reserved, interval = LIMITS[provider]
        if not {"max_requests", "max_attempts_per_call", "max_input_chars", "max_output_tokens",
                "max_total_tokens", "min_interval_seconds", "provider_deadline_seconds", "timeout_seconds"} <= set(settings):
            raise lab.FieldLabError(f"required spending guards missing for {provider}")
        if not (settings.get('max_requests', requests + 1) <= requests
                and settings.get('max_attempts_per_call') == 1
                and settings.get('max_input_chars', 14_001) <= 14_000
                and settings.get('max_output_tokens', tokens + 1) <= tokens
                and settings.get('max_total_tokens', reserved + 1) <= reserved
                and settings.get('min_interval_seconds', 0) >= interval
                and settings.get('provider_deadline_seconds', 1801) <= 1800
                and settings.get('timeout_seconds', 181) <= (120 if provider == 'nvidia' else 60)):
            raise lab.FieldLabError(f"100 ticker spending guard exceeds the approved {provider} limits")
        if provider == 'openrouter' and settings['model'] != 'openrouter/free' and not settings['model'].endswith(':free'):
            raise lab.FieldLabError("only free OpenRouter models are allowed")
    return config


def _isolated_provider(root: Path, parent: dict, provider: str) -> Path:
    cfg = deepcopy(parent)
    cfg['test_id'] += f'-{provider}'
    cfg['output_directory'] = f"outputs/field_tests/{cfg['test_id']}"
    cfg['providers'] = [provider]
    cfg['provider_settings'] = {provider: parent['provider_settings'][provider]}
    target = root / cfg['output_directory']
    if target.exists():
        raise lab.FieldLabError(f"{provider} output already exists; no provider calls were replayed")
    with TemporaryDirectory(prefix='field-lab-100-', dir=root) as scratch:
        cfg_path = Path(scratch) / 'config.json'
        lab._atomic_json(cfg_path, cfg)
        lab.run(cfg_path, live=True, root=root, _cohort_live=True)
    return target


def _source_stats(cases: dict) -> dict:
    records = [case for case in cases.values() if case['evidence']]
    return {"evidenced_ticker_count": len({row['ticker'] for row in records}),
            "evidenced_case_count": len(records), "total_case_count": len(cases),
            "evidence_record_count": sum(len(row['evidence']) for row in records),
            "cutoff_day_time_unknown_count": sum(
                item.get('publication_time_status') == 'CUTOFF_DAY_TIME_UNKNOWN'
                for row in records for item in row['evidence']
            )}


def _coverage(output: Path, config: dict, rows: dict, stats: dict) -> dict:
    methods = {'nvidia': 'SAVED_NEWS_PROMPT', 'groq': 'SAVED_NEWS_PROMPT', 'gemini': 'SAVED_NEWS_PROMPT',
               'cerebras': 'SAVED_NEWS_PROMPT', 'mistral': 'SAVED_NEWS_PROMPT', 'openrouter': 'SAVED_NEWS_PROMPT'}
    receipts = {}
    counts = {name: Counter() for name in config['providers']}
    contacted = {name: set() for name in config['providers']}
    summary_tickers = {name: set() for name in config['providers']}
    for row in rows.values():
        provider, status = row['provider'], row['status']
        count = counts[provider]
        count[f"case_status_{status}"] += 1
        relative = row.get('receipt')
        if not relative or not (output / relative).is_file():
            continue
        if relative not in receipts:
            response = receipts[relative] = json.loads((output / relative).read_text())['provider_result']
            if provider in {'github', 'sumy'}:
                count['publisher_http_hops'] += int(response.get('usage', {}).get('http_hops') or 0)
        response = receipts[relative]
        if provider in methods and int(response.get('attempts') or 0) > 0:
            contacted[provider].add(row['ticker'])
            count['chat_cases_attempted'] += 1
        detail = response.get('details', {}).get(row['field'], {})
        row['evidence_method'] = detail.get('method') or (methods.get(provider, '') if status == 'FORMAT_VALID' else '')
        row['fetch_status'] = detail.get('fetch_status') or detail.get('status', '')
        row['extraction_method'] = detail.get('extraction_method', '')
        if row['fetch_status']:
            count[f"fetch_status_{row['fetch_status']}"] += 1
        if status == 'FORMAT_VALID':
            summary_tickers[provider].add(row['ticker'])
            count[f"format_valid_{row['evidence_method'] or 'METHOD_UNKNOWN'}"] += 1
    return {**stats, 'providers': {name: {
        'chat_tickers_attempted': len(contacted[name]), 'tickers_with_format_valid_result': len(summary_tickers[name]),
        **dict(counts[name]),
    } for name in config['providers']}}


def _combined(root: Path, config: dict, output: Path, *, live: bool) -> dict:
    _, input_path, source, _, cutoff = lab._validate_config(config, root)
    cases, _, _, _ = lab._load_and_validate_input(input_path, config, cutoff, root, source)
    rows, history = lab._read_results(output)
    if live:
        for provider in config['providers']:
            sub = root / 'outputs' / 'field_tests' / f"{config['test_id']}-{provider}"
            if sub.is_dir():
                part, old = lab._read_results(sub)
                rows.update(part)
                history.extend(old)
                for name in ('receipts', f'provider_usage_{provider}.json'):
                    item = sub / name
                    if item.is_dir():
                        shutil.copytree(item, output / name, dirs_exist_ok=True)
                    elif item.is_file():
                        shutil.copy2(item, output / name)
                if (sub / 'manifest.json').is_file():
                    (output / 'provider_manifests').mkdir(exist_ok=True)
                    shutil.copy2(sub / 'manifest.json', output / 'provider_manifests' / f'{provider}.json')
            for ticker, field in cases:
                row = rows[lab._result_key(provider, ticker, field)]
                if row['status'] == 'CALL_IN_PROGRESS':
                    row.update(status='CALL_INTERRUPTED_UNKNOWN', terminal=True)
                elif row['status'] in {'NOT_STARTED', 'PREPARED_NOT_LIVE'}:
                    row.update(status='PROVIDER_JOB_INCOMPLETE', terminal=False)
    coverage = _coverage(output, config, rows, _source_stats(cases))
    summary, _ = lab._write_artifacts(output, config, rows, history, cases, live, False)
    summary['cohort_coverage'] = coverage
    lab._atomic_json(output / 'summary.json', summary)
    lab._atomic_json(output / 'coverage.json', coverage)
    uncertain = json.loads(input_path.read_text())['uncertain_evidence']
    lab._atomic_json(output / 'uncertain_evidence.json', uncertain)
    report = output / 'REPORT.md'
    body = report.read_text().replace('| Accepted |', '| Format valid |').replace('| HTTP attempts |', '| Metered attempts |')
    report_tail = [
        '', f"Saved evidence: {coverage['evidenced_ticker_count']}/100 tickers; "
        f"{coverage['evidenced_case_count']}/{coverage['total_case_count']} ticker/weeks; "
        f"{coverage['evidence_record_count']} records. {coverage['cutoff_day_time_unknown_count']} cutoff-day records "
        "were kept with their saved dates and explicitly marked as lacking a publication time; see uncertain_evidence.json.",
        '', '| Provider | Metered attempts / cap | Chat tickers attempted | Publisher HTTP hops | Publisher text | URL summary | Saved snippet | Headline only |',
        '|---|---:|---:|---:|---:|---:|---:|---:|',
    ]
    for provider, count in coverage['providers'].items():
        report_tail.append(f"| {provider} | {summary['providers'][provider]['http_attempt_count']} / "
                           f"{config['provider_settings'][provider]['max_requests']} | "
                           f"{count['chat_tickers_attempted']} | {count.get('publisher_http_hops', 0)} | "
                           f"{count.get('format_valid_ARTICLE_TEXT', 0)} | "
                           f"{count.get('format_valid_URL_SUMMARY_UNVERIFIED', 0)} | "
                           f"{count.get('format_valid_SOURCE_SNIPPET', 0)} | {count.get('format_valid_HEADLINE_ONLY', 0)} |")
    report_tail.extend(['', 'Chat providers received identical saved headlines and available snippets. Summarize.Free '
                        'received URLs only; its article access could not be verified. GitHub and Sumy tried publisher '
                        'text first and recorded snippet or headline fallbacks separately. The last four columns count '
                        'format-valid results by input type; that check does not establish factual support. Metered '
                        'attempts are provider HTTP calls or local article URL attempts, whose redirect hops are counted '
                        'separately. See coverage.json for quota, credential, URL and format outcomes.'])
    lab._atomic_text(report, body.rstrip() + '\n' + '\n'.join(report_tail) + '\n')
    lab._atomic_json(output / 'run_receipt.json', {
        'test_id': config['test_id'], 'status': summary['status'], **lab._github_ci_metadata(),
        'input_sha256': config['input_sha256'], 'source_run_id': SOURCE_RUN,
        'source_recollected': False, 'production_screener_modified': False, 'factual_support_review': 'PENDING',
    })
    return summary


def run(root: Path, path: Path, *, live: bool = False, finalize: bool = False) -> dict:
    config = validate(root, path, live=live or finalize)
    output = root / config['output_directory']
    if not finalize:
        if live and output.exists():
            raise lab.FieldLabError("output already exists; the live cohort is never replayed")
        lab.run(path, root=root)
    failures = []
    if live:
        with ThreadPoolExecutor(max_workers=len(LIMITS)) as executor:
            futures = {name: executor.submit(_isolated_provider, root, config, name) for name in LIMITS}
            for name, future in futures.items():
                try:
                    future.result()
                except Exception as exc:
                    # Do not copy arbitrary provider exception text into a run log.
                    failures.append(f'{name}:{type(exc).__name__}')
    summary = _combined(root, config, output, live=live or finalize)
    if failures:
        raise lab.FieldLabError(f"one or more isolated jobs stopped: {', '.join(failures)}")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('freeze', 'check', 'prepare', 'run', 'finalize'))
    parser.add_argument('--config', default=TEMPLATE)
    args = parser.parse_args()
    try:
        if args.action == 'freeze':
            lab._atomic_json(ROOT / INPUT, freeze(ROOT))
            print(lab._sha256_file(ROOT / INPUT))
        elif args.action == 'prepare':
            before, after = os.environ.get('BEFORE_SHA', ''), os.environ.get('GITHUB_SHA', '')
            if not all(re.fullmatch(r'[a-f0-9]{40}', sha) for sha in (before, after)):
                raise lab.FieldLabError("a real push range is required")
            changes = subprocess.run(['git', 'diff', '--name-status', before, after], cwd=ROOT,
                                     check=True, capture_output=True, text=True).stdout.splitlines()
            if len(changes) != 1 or not changes[0].startswith('A\t'):
                raise lab.FieldLabError("one newly added cohort request must be in its own commit")
            relative = changes[0].split('\t', 1)[1]
            if not REQUEST.fullmatch(relative):
                raise lab.FieldLabError("unexpected cohort request path")
            cfg = validate(ROOT, ROOT / relative, live=True)
            with open(os.environ['GITHUB_ENV'], 'a', encoding='utf-8') as handle:
                handle.write(f"FIELD_LAB_100_CONFIG={relative}\nFIELD_LAB_100_OUTPUT={cfg['output_directory']}\n")
        else:
            path = lab._safe_repo_path(ROOT, args.config, 'cohort config')
            summary = run(ROOT, path, live=args.action == 'run', finalize=args.action == 'finalize')
            print(summary['status'])
    except (lab.FieldLabError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f'field_lab_100: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
