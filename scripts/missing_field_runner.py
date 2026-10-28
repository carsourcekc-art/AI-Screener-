#!/usr/bin/env python3
"""Prepare, research, validate and export one immutable CSV research session."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from screener.missing_field_runner import (create_session, load, pending_work,
    read, record_result, register_control, run_adapters, export_session, stop_session)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='action', required=True)
    init = sub.add_parser('prepare')
    init.add_argument('--baseline', required=True)
    init.add_argument('--cutoff', required=True)
    init.add_argument('--session', required=True)
    init.add_argument('--workers', type=int, default=5)
    init.add_argument('--queue', help='Existing hash-bound chatgpt_work_queue.json; avoids recollection')
    for name in ('next', 'record', 'control', 'run', 'export', 'stop'):
        a = sub.add_parser(name)
        a.add_argument('--session', required=True)
        if name in ('record', 'control'): a.add_argument('--receipt', required=True)
        if name == 'run':
            a.add_argument('--worker-command', required=True, help='Explicit JSON argv list; no shell')
            a.add_argument('--fallback-command', help='Explicit JSON argv for pending-only fallback')
            a.add_argument('--timeout', type=float, default=180)
        if name == 'export':
            a.add_argument('--output', required=True)
            a.add_argument('--allow-partial', action='store_true')
    args = p.parse_args(argv)
    try:
        if args.action == 'prepare':
            result = create_session(args.baseline, args.session, args.cutoff, args.workers, read(args.queue) if args.queue else None)
        elif args.action == 'next':
            m, s = load(args.session)
            result = {'run_id': m['run_id'], 'active': s['active'], 'workers': s['workers'], 'pending': pending_work(m, s)}
        elif args.action == 'stop': result = stop_session(args.session)
        elif args.action == 'record': result = record_result(args.session, read(args.receipt))
        elif args.action == 'control':
            register_control(args.session, read(args.receipt)); result = {'recorded': True}
        elif args.action == 'run':
            pending = run_adapters(args.session, json.loads(args.worker_command), args.timeout,
                json.loads(args.fallback_command) if args.fallback_command else None)
            result = {'complete': not pending, 'pending': pending}
        else:
            result = export_session(args.session, args.output, args.allow_partial)
        print(json.dumps(result, ensure_ascii=False))
        if (args.action == 'run' and result['pending']) or (args.action == 'export' and not result['complete']):
            return 2
        if args.action == 'record' and result['rejected_fields']:
            return 2
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({'error': str(exc), 'complete': False}), file=sys.stderr)
        return 2

if __name__ == '__main__':
    sys.exit(main())
