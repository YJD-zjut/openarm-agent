"""One developer transport on the verified common simulation tree, no policy."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

out = Path(os.environ['R04_OUTPUT'])
prior = out.parent / 'I01-R06BCOM1'
manifest = json.loads((prior/'sources.json').read_bytes())
assert manifest['common'] == '5f9c08642b9789771dd9960f71d83da12d0b623f'
stage = out/'stage'
for name, oid in manifest['files'].items():
    data = (prior/'stage'/name).read_bytes()
    assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest() == oid
    target = stage/name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
# Local detached ref for the actual duplex run metadata. Inputs are a staged subset.
objects = subprocess.check_output(['git','rev-parse','--path-format=absolute','--git-common-dir'],text=True).strip()
subprocess.run(['git','init','-q',str(stage)],check=True)
(stage/'.git/objects/info/alternates').write_text(objects+'/objects\n')
(stage/'.git/HEAD').write_text(manifest['common']+'\n')
assert subprocess.check_output(['git','-C',str(stage),'rev-parse','HEAD^{commit}'],text=True).strip()==manifest['common']
sim = stage/'simulation'
(sim/'runs').mkdir()
(sim/'rua_r06m/join_change.py').write_bytes(Path(__file__).with_name('join_change.py').read_bytes())
placement = sys.argv[2:] == ['placement']
if placement:
    (sim/'rua_r06m/b_place.py').write_bytes(Path(__file__).with_name('b_place.py').read_bytes())
env = dict(os.environ, PYTHONNOUSERSITE='1', PYTHONPATH=os.pathsep.join(map(str, (
    sim, stage, stage/'src', stage/'integrations/codex_openarm_mcp/src'))))
code = """
import os,json,sys
from pathlib import Path
from unittest.mock import patch
from rua_r06 import body
if sys.argv[2]=='placement':
    from rua_r06m.b_place import Caller,TASKS,trace,OUT
else:
    from rua_r06m.join_change import Caller,TASKS,trace,OUT
from rua_r05m import simple_framework
for i,t in enumerate(TASKS):
    (OUT/str(i)).write_text(t)
caller = Caller('openarm-g-native')
args = ['openarm-continuation', OUT.name, '--layout','single','--vlm-port','19151',
        '--semantic-port','19152','--deployment-file','unused','--request-journal','unused',
        '--local-watch-port',sys.argv[1],'--motion-review','overlap',
        '--task-file',str(OUT/'0'),'--followup-task-file',str(OUT/'1')]
with patch.object(simple_framework,'build_client',return_value=caller):
    body.main(args)
root, = Path('runs').iterdir()
(OUT/'run').write_text(root.name)
events = json.loads((root/'events.json').read_bytes())
ops = json.loads((root/'operations.json').read_bytes())
print(root.name,events['termination'],len(ops),caller.n,flush=True)
assert events['termination']=='stop'
t = trace(root)
if sys.argv[2]!='placement':
    assert len(ops)==1 and caller.n==9 and [r['goal'] for r in t['turns']]==[0]*5+[1]*4
(OUT/'trace.json').write_text(json.dumps(t,indent=2))
"""
subprocess.run([sys.executable,'-c',code,sys.argv[1], "placement" if placement else "compare"],check=True,cwd=sim,env=env)

if placement:
    grader = subprocess.check_output(['git','show','b3650364:simulation/rua_r05m/b01_score.py'])
    assert hashlib.sha1(b'blob '+str(len(grader)).encode()+b'\0'+grader).hexdigest()=='7508b06b40dc35084296ea7763546b5ace4afe7a'
    subprocess.run([sys.executable,'-c',grader.decode(),str(sim/'runs'/(out/'run').read_text())],
                   cwd=sim,env=env,check=True)
