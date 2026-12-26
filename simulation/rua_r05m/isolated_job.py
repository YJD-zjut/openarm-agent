"""Launch a registered local R05 diagnostic in a standalone user unit."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys


def start(runtime, tag, command):
    sim = Path(__file__).resolve().parents[1]
    repo = sim.parent
    runtime = Path(runtime).resolve(strict=True)
    if not re.fullmatch(r'(?:M0[1-5]|I0[01])-[A-Z0-9]+', tag):
        raise ValueError('invalid job id')
    trials = Path(__file__).with_name('TRIALS.md')
    if tag not in trials.read_text().split():
        raise ValueError('register ID in TRIALS.md before launch')
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()
    if git('status', '--porcelain', '--untracked-files=no'):
        raise ValueError('tracked files differ from revision')
    head = git('rev-parse', 'HEAD')
    run = runtime / 'R05M-jobs' / tag
    unit = 'evorua-R05M-' + tag
    python = runtime / 'env/bin/python'
    argv = [str(python), *command]
    env = dict(OPENARM_SIM_ROOT=str(runtime), MUJOCO_GL='egl', R04_OUTPUT=str(run),
               PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=os.pathsep.join(map(str, (
                   sim, repo, repo/'src', repo/'integrations/codex_openarm_mcp/src'))))
    run.mkdir(mode=0o700, exist_ok=False)
    script = f"""set -euo pipefail
umask 077
d={shlex.quote(str(run))}
exec >>"$d/log" 2>&1
trap 'rc=$?; echo "$(date -Ins) $rc" >"$d/exit"' EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
trap 'exit 129' HUP
test ! -e "$d/start"
echo "$(date -Ins) $$" >"$d/start"
cat /proc/self/cgroup >>"$d/start"
cd {shlex.quote(str(sim))}
test "$(git rev-parse HEAD)" = {head}
git diff --quiet HEAD --
{shlex.join(argv)}
"""
    (run/'request').write_text(json.dumps(dict(
        id='R05M-'+tag, host='laptop', source=head, argv=argv, cwd=str(sim),
        registered=datetime.datetime.now().astimezone().isoformat(), env=env,
        launcher_sha256=hashlib.sha256(script.encode()).hexdigest()), indent=2))
    (run/'run.sh').write_text(script)
    subprocess.run(['systemd-run','--user','--unit='+unit,'--property=Type=exec',
                    *['--setenv='+k+'='+v for k,v in env.items()],
                    '/bin/bash', str(run/'run.sh')], check=True)
    subprocess.run(['systemctl','--user','show',unit,'-p','MainPID','-p','ControlGroup',
                    '-p','ActiveState'], check=True)


if __name__ == '__main__':
    start(sys.argv[1], sys.argv[2], sys.argv[3:])
