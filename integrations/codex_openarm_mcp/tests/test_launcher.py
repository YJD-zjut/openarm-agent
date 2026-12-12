"""Check only non-arming entry paths. No tmux, ROS or hardware."""
from pathlib import Path
import subprocess
import pytest

LAUNCHER = Path(__file__).resolve().parents[1]/'bin/openarm-experiment'


@pytest.mark.parametrize('args',[[],['--check','--confirmed'],['--confirmed','--check']])
def test_launcher_rejects_mixed_modes(tmp_path,args):
    # Substitute the CLI and session wrapper so a regression cannot start either.
    path=tmp_path/'launcher'
    path.write_text(LAUNCHER.read_text().replace('/usr/bin/codex','/bin/false')
                    .replace('/home/yjd/.local/bin/openarm-session','/bin/false'))
    assert subprocess.run(['bash',str(path),*args],cwd=tmp_path).returncode==2


def test_missing_cli_blocks_before_tmux(tmp_path):
    path=tmp_path/'launcher'
    path.write_text(LAUNCHER.read_text().replace('/usr/bin/codex',str(tmp_path/'missing'))
                    .replace('/home/yjd/.local/bin/openarm-session','/bin/false'))
    assert subprocess.run(['bash',str(path),'--confirmed'],cwd=tmp_path).returncode==127
