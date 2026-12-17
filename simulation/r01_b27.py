"""B27 diagnostic: shift commanded X by -40mm for both arms of the comparison, freeze worker-history predictions before close."""
import time,sys
from r01_b23 import predictor
from r01_a11_score import evaluate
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


def original(turn):
    (call,)=json.loads((old/f'{turn}.response').read_text())['choices'][0]['message']['tool_calls']
    fn=call['function']
    return fn['name'],json.loads(fn['arguments'])

def replay(s):
    for turn in (3,4):
        tool,args=original(turn)
        assert s.actor(str(turn),tool,args)['status'] in ('motion_completed','read')
    assert states(arm.run)==states(old)[:47]
    with np.load(old/'4.npz') as packet:
        for k in packet.files:
            if k.startswith(('agentview','robot0_eye_in_hand')) or k in ('eef','quat','jaw'):
                assert np.array_equal(packet[k],arm.data[k]),k
    tool,cmd=original(5)
    route=record['plan']['path']
    assert tool=='move' and len(route)==3 and route[-1]==cmd['xyz_m']
    assert record['plan']['choice']=='0/-1'
    # Diagnostic change to both approach endpoint and lift, not an agent action.
    cmd['xyz_m'][0]-=.040
    route[-1]=cmd['xyz_m']
    route[1]=(np.array(route[-1])+[sign*.025,0,0]).tolist()
    for turn in ('via',5,6,7,8,9):
        tool,args=('move',dict(cmd,xyz_m=route[1])) if turn=='via' else original(turn)
        if turn in (5,8):
            assert args['frame']=='world'
            args['xyz_m'][0]-=.040
        if turn==7:
            history=[]
            for f in arm.run.glob('*.npz'):
                with np.load(f,allow_pickle=False) as packet:
                    if int(packet['steps'])==s.current()['steps'] and len(packet['history'])>=2:
                        history.append(packet['history'])
            h,=history
            (root/'prediction.json').write_text(json.dumps({k:v.tolist() for k,v in predictor(h).items()}))
        result=s.actor(str(turn),tool,args)
        print(turn,result['status'],result.get('reason'),s.current()['steps'],flush=True)
        if tool!='observe':
            (root/f'{turn}.json').write_text(json.dumps(result,indent=2))
        if result['status'] not in ('motion_completed','read'):
            return
    evaluate(s,'K1',time.monotonic()+120)

if not __debug__: raise RuntimeError('checks required')
sign={'minus':-1,'plus':1}[sys.argv[1]]
root=Path('../../R01/b27-'+sys.argv[1])
root.mkdir()
record,=[r for r in map(json.loads,(root.parent/'b19final.jsonl').read_text().splitlines()) if r['run'].startswith('5ea0ab19') and r['turn']==5]
old=Path('runs')/record['run']
pins()
arm=Body(dict(fixture14=4102,initial=0))
(root/'run').write_text(str(arm.run))
try:
    s=Replay(arm)
    try:
        replay(s)
    finally:
        s.close()
finally:
    arm.close()
