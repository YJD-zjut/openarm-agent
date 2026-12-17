"""B18 deterministic physical check of B17 and offline filtering ablation."""
import json
from pathlib import Path
import numpy as np
from r01_first import First
from r01_a11 import Local, Session, TOTAL, EXT, pins

class Body(First):
    window46 = True
    worker_flags = ('--d046-375',)

class Replay(Local):
    def __init__(self, arm):
        self.actor_limit = TOTAL['01'] - EXT
        Session.__init__(self, arm, 'reference', 'deterministic', self.actor_limit)

def states(path):
    return [json.loads(l)['state'] for l in (path/'evaluation/trace.jsonl').read_text().splitlines()]

def move(s, file):
    (call,) = json.loads(file.read_bytes())['choices'][0]['message']['tool_calls']
    assert call['function']['name'] == 'move'
    return s.actor(call['id'],'move',json.loads(call['function']['arguments']))


from r01_b17 import compare, mj

root=Path('../../R01/b18')
root.mkdir()
plans=json.loads((root.parent/'b17final.json').read_text())
ablation={}
for run, results in plans.items():
    old=Path('runs')/run
    model=mj.MjModel.from_xml_path(str(old/'actual.xml'))
    q=states(old)[9][1:8]
    args=dict(frame='world',xyz_m=results['body_diagnostic']['path'][-1],yaw_world_rad=0)
    with np.load(old/'1.npz') as packet:
        ablation[run]=compare(model,packet,args,arm=q,hand_only=True)
        assert compare(model,packet,args,arm=q)==results['body_diagnostic']
(root/'ablation.json').write_text(json.dumps(ablation,indent=2))
old=Path('runs/fd49863ae0754da9858f6c5730cd5486')
plan=plans[old.name]['body_diagnostic']
(call,)=json.loads((old/'4.response').read_text())['choices'][0]['message']['tool_calls']
cmd=json.loads(call['function']['arguments'])
if not __debug__ or len(plan['path'])!=3 or plan['path'][-1]!=cmd['xyz_m']:
    raise RuntimeError('invalid replay')
pins()
arm=Body(dict(fixture14=4102,initial=0))
(root/'run').write_text(str(arm.run))
try:
    s=Replay(arm)
    try:
        assert states(arm.run)==states(old)[:10]
        with np.load(old/'1.npz') as packet:
            for k in packet.files:
                if k.startswith(('agentview','robot0_eye_in_hand')) or k in ('eef','quat','jaw'):
                    assert np.array_equal(packet[k],arm.data[k]),k
        for i,pos in enumerate(plan['path'][1:]):
            result=s.actor(f'planned{i}','move',dict(cmd,xyz_m=pos))
            (root/f'{i}.json').write_text(json.dumps(result,indent=2))
            print(result['status'],result['reason'],result['steps'])
            if result['status']!='motion_completed':
                break
    finally:
        s.close()
finally:
    arm.close()
