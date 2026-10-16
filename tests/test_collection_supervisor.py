import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from screener.collection_supervisor import run_supervised


def command(code):
    return [sys.executable, '-u', '-c', code]


def assert_terminated(identity):
    # /proc can be mounted from an outer PID namespace. Use the identity read
    # by this process from /proc/self, never its os.getpid() namespace alias.
    status = Path(f'/proc/{identity["proc_pid"]}/stat')
    until = time.monotonic() + 1
    while status.exists():
        try:
            fields = status.read_text().split()
        except FileNotFoundError:
            return
        if fields[21] != identity['start_ticks'] or fields[2] == 'Z':
            return
        if time.monotonic() >= until:
            pytest.fail(f'Collector descendant remained alive: {identity}, state {fields[2]}')
        time.sleep(.01)


def identity_code():
    return ("stat=Path('/proc/self/stat').read_text().split(); "
            "identity={'pid':os.getpid(),'proc_pid':int(stat[0]),'start_ticks':stat[21]}; ")


def test_live_child_output_relay_and_success(capsys):
    result = run_supervised(command('print("completed company 1")'), deadline_seconds=2,
                            stall_seconds=1, heartbeat_seconds=.2)
    assert result.returncode == 0
    assert 'completed company 1' in capsys.readouterr().out


def test_nonzero_return_is_failure(tmp_path):
    checkpoint = tmp_path / 'supervision.json'
    with pytest.raises(subprocess.CalledProcessError) as caught:
        run_supervised(command('raise SystemExit(7)'), deadline_seconds=2,
                       stall_seconds=1, checkpoint_file=checkpoint)
    assert caught.value.returncode == 7
    assert json.loads(checkpoint.read_text())['status'] == 'failed'


@pytest.mark.skipif(os.name != 'posix', reason='Linux process group check')
def test_hard_deadline_kills_hanging_child_and_descendant(tmp_path):
    pids = tmp_path / 'pids.json'
    childfile = tmp_path / 'child_identity.json'
    childcode = ('import json,os,time; from pathlib import Path; ' + identity_code() +
                 f'Path({str(childfile)!r}).write_text(json.dumps(identity)); time.sleep(10)')
    code = ('import json,os,subprocess,sys,time\nfrom pathlib import Path\n' + identity_code() + '\n'
            f'child=subprocess.Popen([sys.executable,"-c",{childcode!r}])\n'
            f'childfile=Path({str(childfile)!r})\n'
            'while not childfile.exists(): time.sleep(.005)\n'
            f'Path({str(pids)!r}).write_text(json.dumps([identity,json.loads(childfile.read_text())]))\n'
            'time.sleep(10)')
    started = time.monotonic()
    with pytest.raises(TimeoutError, match='total time'):
        # Allow the fixture to launch and record both processes on a busy host.
        # The former 150ms limit could kill it before the identity file existed,
        # testing interpreter startup rather than descendant cleanup.
        run_supervised(command(code), deadline_seconds=1.5, stall_seconds=2,
                       heartbeat_seconds=.03)
    assert time.monotonic() - started < 3
    for identity in json.loads(pids.read_text()):
        assert_terminated(identity)


def test_parent_heartbeats_never_reset_stall_counter(capsys, tmp_path):
    checkpoint = tmp_path / 'status.json'
    started = time.monotonic()
    with pytest.raises(TimeoutError, match='no progress'):
        run_supervised(command('import time;time.sleep(10)'), deadline_seconds=2,
                       stall_seconds=.18, heartbeat_seconds=.03, checkpoint_file=checkpoint)
    assert time.monotonic() - started < 1
    assert 'Collector supervision:' in capsys.readouterr().out
    assert json.loads(checkpoint.read_text())['status'] == 'stalled'


def test_real_child_progress_prevents_stall():
    code = 'import time\nfor i in range(6):\n print("completed",i,flush=True)\n time.sleep(.06)\n'
    assert run_supervised(command(code), deadline_seconds=2, stall_seconds=.2,
                          heartbeat_seconds=.03).returncode == 0


def test_progress_file_mtime_counts_without_stdout(tmp_path):
    progress = tmp_path / 'progress.json'
    code = ('import time\nfrom pathlib import Path\n'
            f'p=Path({str(progress)!r})\n'
            'for i in range(5):\n p.write_text(str(i))\n time.sleep(.3)\n')
    # Total child runtime exceeds the stall limit, so actual file progress is
    # required. Allow enough startup time for a busy hosted runner.
    result = run_supervised(command(code), deadline_seconds=5, stall_seconds=1,
                            heartbeat_seconds=.03, progress_file=progress)
    assert result.returncode == 0 and progress.read_text() == '4'


def test_continuous_output_cannot_extend_total_deadline():
    with pytest.raises(TimeoutError, match='total time'):
        run_supervised(command('import time\nwhile True:\n print("progress",flush=True)\n time.sleep(.02)'),
                       deadline_seconds=.2, stall_seconds=1, heartbeat_seconds=.03)


@pytest.mark.skipif(os.name != 'posix', reason='Linux process group check')
def test_failed_parent_cannot_leave_detached_output_child_running(tmp_path):
    pidfile = tmp_path / 'descendant.pid'
    childcode = ('import json,os,time; from pathlib import Path; ' + identity_code() +
                 f'Path({str(pidfile)!r}).write_text(json.dumps(identity)); time.sleep(10)')
    code = ('import subprocess,sys,time\nfrom pathlib import Path\n'
            f'child=subprocess.Popen([sys.executable,"-c",{childcode!r}],'
            'stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)\n'
            f'while not Path({str(pidfile)!r}).exists(): time.sleep(.005)\n'
            'raise SystemExit(9)')
    with pytest.raises(subprocess.CalledProcessError):
        run_supervised(command(code), deadline_seconds=2, stall_seconds=1)
    assert_terminated(json.loads(pidfile.read_text()))


def test_repeated_warning_output_cannot_reset_production_stall(capsys):
    code = 'import time\nwhile True:\n print("Warning: repeated failure",flush=True)\n time.sleep(.03)'
    with pytest.raises(TimeoutError, match='no progress'):
        run_supervised(command(code), deadline_seconds=2, stall_seconds=.2,
                       heartbeat_seconds=.03, progress_prefixes=('Collection progress:',))
    assert 'Warning: repeated failure' in capsys.readouterr().out


def test_configured_operation_progress_prevents_stall():
    code = 'import time\nfor i in range(5):\n print("Collection progress:",i,flush=True)\n time.sleep(.06)'
    assert run_supervised(command(code), deadline_seconds=2, stall_seconds=.2,
                          heartbeat_seconds=.03, progress_prefixes=('Collection progress:',)).returncode == 0

