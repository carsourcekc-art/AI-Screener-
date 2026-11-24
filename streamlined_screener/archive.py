"""Prepare immutable dated run exports inside an existing repository checkout."""
import json
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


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
    names = {'finviz.csv': 'gitwiz.csv', 'micro.csv': 'micro.csv', 'small.csv': 'small.csv',
             'mid.csv': 'mid.csv', 'market_report.csv': 'market_report.csv', 'screener.xlsx': 'screener.xlsx', 'status.json': 'settings.json'}
    for entry in root.glob('*settings.json'):
        try:
            previous = json.loads(entry.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if str(previous.get('archive_run_id')) == str(run_id):
            return entry.name.removesuffix('settings.json')
    for i in range(1, 10000):
        prefix = day + (str(i) if i > 1 else '')
        if not any((root / (prefix + suffix)).exists() for suffix in names.values()):
            break
    else:
        raise ValueError('Too many same day archives')
    if not (source / 'finviz.csv').exists():
        raise ValueError('No screener CSV to archive')
    for filename, suffix in names.items():
        path = source / filename
        if not path.is_file():
            continue
        dest = root / (prefix + suffix)
        if filename == 'status.json':
            metadata = dict(status, archive_run_id=str(run_id), archive_prefix=prefix,
                            archive_date_central=day, archive_files={k: prefix + v for k, v in names.items() if (source / k).is_file()})
            dest.write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
        else:
            shutil.copyfile(path, dest)
    return prefix


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument('output')
    p.add_argument('checkout')
    p.add_argument('run_id')
    args = p.parse_args()
    print(archive_run(args.output, args.checkout, args.run_id))
