"""Independent archived simulation audit only. No policy import or dispatch."""
import hashlib
import json
import os
from pathlib import Path
import shutil

import numpy as np
from scipy.spatial.transform import Rotation
from evaluate import evaluate
from rua_e.tasks import grade

src=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources/85a5981'
out=Path(os.environ['R04_OUTPUT'])
read=lambda p:json.loads((src/p).read_bytes())
manifest=read('manifest.json')
def verify():
    included=[r for r in manifest['files'] if r['included']]
    assert len(set(x['file'] for x in included))==len(included)==32
    for entry in included:
        b=(src/entry['file']).read_bytes()
        assert hashlib.sha256(b).hexdigest()==entry['sha256'] and len(b)==entry['bytes']
verify()
rid=Path(manifest['source_run']).name
assert rid=='e944488e33e84bd0a37377fa00b48394'
assert read('job/start.json')['code']=='c38bbb7c2cebff4aa71ef21cfef8d00e0673c41c'
calls=read('job/calls.json')
assert len(calls)==7
assert all(a['after']==b['before'] for a,b in zip(calls,calls[1:]))
for i,field in [(1,'concrete_blockers'),(4,'after_operation')]:
    c=calls[i]
    r=c['result']
    assert c['before']==c['after'] and r['status']=='not_started' and r['dispatched'] is False
    assert field in str(r['issues'])
ops=read('run/operations.json')
assert len(ops)==len({o['attempt_id'] for o in ops})==2
for n,(op,c) in enumerate(zip(ops,[calls[3],calls[5]]),1):
    assert op['tool']==c['tool'] and op['intent']==c['args'] and c['args']['after_operation']==n-1
    for k in ['attempt_id','operation_number','status','halted']:
        assert op[k]==c['result'][k]
    assert op['operation_number']==n and op['status']=='completed' and not op['halted']
    for when in ['before','after']:
        assert op['actual_'+when]['sim_time']==c[when]['time_s']
        assert op['actual_'+when]['run_id']==rid
    assert c['after']['time_s']>c['before']['time_s']
assert calls[5]['args']==dict(calls[4]['args'],after_operation=1)
scratch=out/rid
shutil.copytree(src/'run',scratch)
(scratch/'evaluation.json').unlink()
report=evaluate(scratch)
g=grade('E05','hold',read('run/config.json'),report)
assert g==read('job/physical.json')
with np.load(scratch/'physics.npz') as raw:
    q=raw['qpos'];time=raw['time'];assert np.all(np.diff(time)>0)
    addr=read('run/layout.json')['block0']
    select=(time>=calls[5]['before']['time_s'])&(time<=calls[5]['after']['time_s'])
    pos=q[select,addr:addr+3]
    object_delta=pos[-1]-pos[0]
a,b=[np.array(ops[1]['actual_'+suffix]['tcp_pose']['T_base_tcp']) for suffix in ('before','after')]
delta=b[:3,3]-a[:3,3]
assert np.allclose(delta,ops[1]['actual_delta']['translation_m'])
result=dict(run=rid,grade=g,verified=32,files=len(manifest['files']),tcp_delta_m=delta.tolist(),
            sampled_object_delta_m=object_delta.tolist(),interval_s=[time[select][0],time[select][-1]],
            angle_rad=Rotation.from_matrix(b[:3,:3]@a[:3,:3].T).magnitude(),
            error_m=np.linalg.norm(delta-ops[1]['intent']['translation_m']))
verify()
(out/'summary.json').write_text(json.dumps(result,indent=2))
print(result)
