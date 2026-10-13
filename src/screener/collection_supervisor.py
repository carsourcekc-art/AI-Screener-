"""A visible, bounded collector run: no automatic full-run restart."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import queue
import signal
import subprocess
import threading
import time


def _seconds(value, name):
    if isinstance(value, bool):
        raise ValueError(f'{name} must be finite and positive')
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f'{name} must be finite and positive')
    return result


def _mtime(path):
    try:
        return path.stat().st_mtime_ns if path is not None else None
    except OSError:
        return None


def _stop(process):
    if os.name == 'posix':
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif process.poll() is None:
        process.kill()
    process.wait(timeout=5)


def run_supervised(command, *, cwd=None, env=None, deadline_seconds=9900,
                   stall_seconds=180, heartbeat_seconds=30, progress_file=None,
                   checkpoint_file=None, progress_prefixes=None):
    """Relay child output; kill its whole process group on stall or deadline.

    Parent heartbeats only show that supervision is alive. They do not reset
    the no-progress timer. An output line or changed progress-file timestamp
    does reset it. With ``progress_prefixes``, only matching child output lines
    count, so repeated warnings cannot hide a stuck production operation.
    No command, environment, or credentials are printed by this
    wrapper. Optional checkpoints contain counts/times only.
    """
    deadline_seconds = _seconds(deadline_seconds, 'deadline_seconds')
    stall_seconds = _seconds(stall_seconds, 'stall_seconds')
    heartbeat_seconds = _seconds(heartbeat_seconds, 'heartbeat_seconds')
    if progress_prefixes is not None:
        if (not isinstance(progress_prefixes, (tuple, list)) or not progress_prefixes
                or any(not isinstance(prefix, str) or not prefix for prefix in progress_prefixes)):
            raise ValueError('progress_prefixes must contain nonempty strings')
        progress_prefixes = tuple(progress_prefixes)
    progress_path = Path(progress_file) if progress_file else None
    if progress_path is not None and not progress_path.is_absolute() and cwd:
        progress_path = Path(cwd) / progress_path
    checkpoint_path = Path(checkpoint_file) if checkpoint_file else None
    if checkpoint_path is not None and not checkpoint_path.is_absolute() and cwd:
        checkpoint_path = Path(cwd) / checkpoint_path
    initial_mtime = _mtime(progress_path)
    started = last_progress = time.monotonic()
    next_heartbeat = started + heartbeat_seconds
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, errors='replace', bufsize=1,
                               start_new_session=(os.name == 'posix'))
    output = queue.Queue(maxsize=1000)
    reader_done = threading.Event()
    def read_output():
        try:
            for line in process.stdout:
                output.put(line)
        finally:
            reader_done.set()
    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    lines = 0
    observed_mtime = initial_mtime
    def checkpoint(status):
        if checkpoint_path is None:
            return
        now = time.monotonic()
        data = {'status': status, 'output_lines': lines,
                'elapsed_seconds': round(now - started, 3),
                'seconds_without_progress': round(now - last_progress, 3)}
        try:
            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = checkpoint_path.with_name(checkpoint_path.name + '.tmp')
            temporary.write_text(json.dumps(data) + '\n')
            temporary.replace(checkpoint_path)
        except OSError:
            # Saving a display checkpoint cannot restart or block collection.
            pass
    checkpoint('running')
    try:
        while True:
            # Drain a bounded number per cycle so noisy output cannot postpone
            # checking the actual deadline indefinitely.
            for _ in range(1000):
                try:
                    line = output.get_nowait()
                except queue.Empty:
                    break
                print(line, end='', flush=True)
                lines += 1
                if progress_prefixes is None or line.lstrip().startswith(progress_prefixes):
                    last_progress = time.monotonic()
            current_mtime = _mtime(progress_path)
            if current_mtime is not None and current_mtime != observed_mtime:
                last_progress = time.monotonic()
            observed_mtime = current_mtime
            now = time.monotonic()
            returncode = process.poll()
            if returncode is not None and reader_done.is_set() and output.empty():
                checkpoint('completed' if returncode == 0 else 'failed')
                if returncode:
                    raise subprocess.CalledProcessError(returncode, command)
                return subprocess.CompletedProcess(command, returncode)
            if now - started >= deadline_seconds:
                _stop(process)
                checkpoint('deadline_exceeded')
                raise TimeoutError('Collector exceeded its total time limit; process group stopped')
            if now - last_progress >= stall_seconds:
                _stop(process)
                checkpoint('stalled')
                raise TimeoutError('Collector made no progress; process group stopped')
            if now >= next_heartbeat:
                print(f'Collector supervision: {int(now - started)} seconds elapsed; '
                      f'{int(now - last_progress)} seconds since progress', flush=True)
                checkpoint('running')
                next_heartbeat = now + heartbeat_seconds
            time.sleep(min(.05, max(.001, started + deadline_seconds - now),
                           max(.001, last_progress + stall_seconds - now)))
    finally:
        # Stop remaining descendants even if their original parent already
        # exited and they redirected their own output away from this pipe.
        _stop(process)
        reader.join(timeout=.2)
        if reader_done.is_set():
            process.stdout.close()
