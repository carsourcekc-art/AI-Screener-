"""Publish one Excel workbook per run and a simple results page."""
import json
import os
import subprocess
import sys
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from .diagnostics import issue_summary


CENTRAL = ZoneInfo('America/Chicago')


def results_date(central_start):
    """Return the calendar date assigned to a run started in Central time."""
    day = central_start.date()
    if central_start.hour < 6:
        return day - timedelta(days=1)
    return day


def write_results_page(checkout, records):
    root = Path(checkout) / 'screener_results'
    root.mkdir(parents=True, exist_ok=True)
    lines = ['# Past screener results', '', '[Start a new run](../SCREENER_START_HERE.md)', '',
             'Runs started before 6 a.m. Central use the previous calendar date. Run time shows the actual start in Central. Older downloads may still have the original date in the filename.', '',
             'Download Excel saves the workbook directly when available. For older results, open the Excel file page and press its download icon. Your browser controls Open/Share options.', '',
             '| Results date | Run time | Finviz tickers | Results | Issues |', '| :--- | :--- | :--- | :--- | :--- |']
    for item in sorted(records, key=lambda x: x['started_at'], reverse=True):
        started = datetime.fromisoformat(item['started_at']).astimezone(CENTRAL)
        day = results_date(started).strftime('%b %d, %Y')
        when = started.strftime('%b %d, %Y %I:%M %p')
        count = item.get('finviz_count', 'Not recorded')
        summary = item.get('issue_summary', 'Issue details were not saved for this run.')
        summary = str(summary).replace('|', '/').replace('\n', ' ')
        download = item.get('download_url')
        link = f"[Download Excel]({download})" if download else f"[Download Excel (file page)]({item['filename']})"
        lines.append(f"| {day} | {when} | {count} | {link} | {summary} |")
    if not records:
        lines += ['', 'No saved runs yet.']
    (root / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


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
    day = results_date(started.astimezone(CENTRAL)).strftime('%m%d%y')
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

 
def publish_download(checkout, run_id):
    """Publish an attachment download, without changing the archived workbook."""
    checkout = Path(checkout)
    index = checkout / 'docs/internal/screener_results_index.json'
    records = json.loads(index.read_text(encoding='utf-8'))
    item = next(row for row in records if str(row['run_id']) == str(run_id))
    repo = os.environ.get('GITHUB_REPOSITORY')
    target = os.environ.get('GITHUB_SHA')
    if not repo or not target:
        raise ValueError('GitHub repository and commit are required')
    tag = f"screener-download-{run_id}"
    workbook = checkout / 'screener_results' / item['filename']
    if not workbook.is_file():
        raise ValueError('Archived Excel workbook is missing')
    base = ['gh', 'release']
    try:
        existing = subprocess.run(base + ['view', tag, '--repo', repo],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  timeout=30)
        if existing.returncode == 0:
            command = base + ['upload', tag, str(workbook), '--clobber', '--repo', repo]
        else:
            command = base + ['create', tag, str(workbook), '--target', target,
                              '--title', f"Screener Excel {item['filename']}",
                              '--notes', 'Original archived Excel workbook.',
                              '--repo', repo]
        subprocess.run(command, check=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f'Excel attachment publishing failed; saved file page remains available: {exc}', file=sys.stderr)
        return False
    item['download_url'] = f"https://github.com/{repo}/releases/download/{tag}/{item['filename']}"
    index.write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')
    write_results_page(checkout, records)
    return True


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument('output')
    p.add_argument('checkout')
    p.add_argument('run_id')
    p.add_argument('--publish-download', action='store_true')
    args = p.parse_args()
    print(archive_run(args.output, args.checkout, args.run_id))
    if args.publish_download:
        publish_download(args.checkout, args.run_id)
