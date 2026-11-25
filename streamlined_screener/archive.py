"""Publish one Excel workbook per run and a simple results page."""
import json
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def write_results_page(checkout, records):
    root = Path(checkout) / 'screener_results'
    root.mkdir(parents=True, exist_ok=True)
    lines = ['# Past screener results', '', '[Start a new run](../SCREENER_START_HERE.md)', '',
             'Times are Central. Each download contains the screener workbook.', '',
             '| Run time | Finviz tickers | Results | Issues |', '| :--- | :--- | :--- | :--- |']
    for item in sorted(records, key=lambda x: x['started_at'], reverse=True):
        when = datetime.fromisoformat(item['started_at']).astimezone(ZoneInfo('America/Chicago')).strftime('%b %d, %Y %I:%M %p')
        count = item.get('finviz_count', 'Not recorded')
        summary = item.get('issue_summary', 'Issue details were not saved for this run.')
        summary = str(summary).replace('|', '/').replace('\n', ' ')
        lines.append(f"| {when} | {count} | [Download Excel]({item['filename']}?raw=true) | {summary} |")
    if not records:
        lines += ['', 'No saved runs yet.']
    (root / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def issue_summary(status):
    state = str(status.get('status', 'UNKNOWN')).replace('_', ' ').title()
    issues = status.get('collection_errors', []) + status.get('market_report_errors', [])
    sources = list(dict.fromkeys(str(i.get('source', 'Unknown')) for i in issues))
    if sources:
        details = 'Issues reported by ' + ', '.join(sources[:4]) + (f' and {len(sources)-4} other sources' if len(sources) > 4 else '') + '.'
    else:
        details = 'No source errors recorded; some fields may be missing.'
    if status.get('budget_exhausted'):
        details += ' The run reached its time limit.'
    return state + '. ' + details


def archive_run(output, checkout, run_id):
    output, checkout = Path(output), Path(checkout)
    candidates = list(output.glob('*/status.json'))
    if len(candidates) != 1:
        raise ValueError('Expected exactly one run status file')
    source = candidates[0].parent
    status = json.loads(candidates[0].read_text(encoding='utf-8'))
    started = datetime.fromisoformat(status['started_at'])
    if started.tzinfo is None:
        raise ValueError('Run start must have a timezone')
    day = started.astimezone(ZoneInfo('America/Chicago')).strftime('%m%d%y')
    root = checkout / 'screener_results'
    root.mkdir(parents=True, exist_ok=True)
    index = checkout / 'docs' / 'internal' / 'screener_results_index.json'
    records = json.loads(index.read_text()) if index.exists() else []
    for item in records:
        if str(item['run_id']) == str(run_id):
            if not (root / item['filename']).is_file():
                raise ValueError('Archived workbook is missing')
            write_results_page(checkout, records)
            return item['prefix']
    workbook = source / 'screener.xlsx'
    if not workbook.is_file():
        # Recover a stopped run from its last atomic checkpoint without recollection.
        import gzip
        from .output import save
        checkpoint = source / 'state.json.gz'
        if not checkpoint.is_file():
            raise ValueError('No workbook or recoverable checkpoint to archive')
        with gzip.open(checkpoint, 'rt', encoding='utf-8') as handle:
            state = json.load(handle)
        status = dict(state['status'])
        if status.get('status') == 'RUNNING':
            status['status'] = 'PARTIAL'
        save(source, state['broad'], state['selected'], status, final=True)
    for i in range(1, 10000):
        prefix = day + (str(i) if i > 1 else '')
        if not list(root.glob(prefix + 'gitwiz.*')) and not (root / (prefix + 'screener.xlsx')).exists():
            break
    else:
        raise ValueError('Too many same day archives')
    filename = prefix + 'gitwiz.xlsx'
    temporary = root / (filename + '.tmp')
    shutil.copyfile(workbook, temporary)
    temporary.replace(root / filename)
    records.append({'run_id': str(run_id), 'prefix': prefix, 'filename': filename,
                    'started_at': status['started_at'], 'status': status.get('status', 'PARTIAL'),
                    'finviz_count': status.get('counts', {}).get('finviz', 'Not recorded'),
                    'issue_summary': issue_summary(status)})
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')
    write_results_page(checkout, records)
    return prefix


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument('output')
    p.add_argument('checkout')
    p.add_argument('run_id')
    args = p.parse_args()
    print(archive_run(args.output, args.checkout, args.run_id))
