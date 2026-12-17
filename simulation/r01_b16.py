"""B16 deterministic route contrast to B15. Same world endpoint via B11 approach."""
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

root = Path('../../R01/b16')
old = Path('runs/54e726d85c87469397d6b88636dcb3bd')
if not __debug__: raise RuntimeError('requires checks')
pins()
root.mkdir()
arm = Body(dict(fixture14=4102,initial=0))
(root/'run').write_text(str(arm.run))
try:
    s = Replay(arm)
    try:
        for turn in (2,):
            assert move(s, old/f'{turn}.response')['status']=='motion_completed'
            assert s.actor(f'obs{turn}','observe',{})['status']=='read'
        assert states(arm.run)[:10] == states(Path('runs/fd49863ae0754da9858f6c5730cd5486'))[:10]
        current = states(arm.run)
        assert len(current)==42 and current==states(old)[:42]
        with np.load(old/'3.npz',allow_pickle=False) as packet:
            keys = [k for k in packet if k.startswith(('agentview','robot0_eye_in_hand'))]
            print('matched states',len(current),'arrays',keys,flush=True)
            assert len(keys)>=8 and all(np.array_equal(packet[k],arm.data[k]) for k in keys)
        result = move(s,Path('runs/fd49863ae0754da9858f6c5730cd5486/4.response'))
        (root/'result.json').write_text(json.dumps(result,indent=2))
        print(result['status'],result.get('reason'),s.current()['steps'])
    finally:
        s.close()
finally:
    arm.close()
