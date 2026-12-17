"""B20 frozen K1 endpoint via B19 diagnostic route, independent replay."""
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

root=Path('../../R01/b20')
root.mkdir()
record,=[r for r in map(json.loads,(root.parent/'b19final.jsonl').read_text().splitlines()) if r['run'].startswith('5d23b1bb')]
old=Path('runs')/record['run']
plan=record['plan']
(call,)=json.loads((old/'3.response').read_text())['choices'][0]['message']['tool_calls']
cmd=json.loads(call['function']['arguments'])
if not __debug__ or len(plan['path'])!=3 or plan['path'][-1]!=cmd['xyz_m']:
    raise RuntimeError('invalid replay')
pins()
arm=Body(dict(fixture14=3302,initial=0))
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
