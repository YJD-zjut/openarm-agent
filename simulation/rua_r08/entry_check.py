"""Offline comparison with Monitor E1 --check record, no model or physical call."""
import json,sys,subprocess
from pathlib import Path
from rua_r05.__main__ import select

def compare(log):
    expected=json.loads(log.read_bytes())
    args=['openarm-r08','--','R08-Dry','--check']
    assert select(args)==('rua_r08m.episode',['R08-Dry','--check'])
    actual=json.loads(subprocess.check_output([sys.executable,'-m','rua_r06',*args]))
    assert actual==expected
    assert actual['task']==Path(__file__).with_name('relocate.txt').read_text().strip()
    return dict(tools=actual['tool_count'],modules=len(actual['modules']),schema=actual['schema'],
                digest=actual['digest'],writes=actual['writes'],same_initial_task=True)
if __name__=='__main__':print(json.dumps(compare(Path(sys.argv[1])),indent=2))
