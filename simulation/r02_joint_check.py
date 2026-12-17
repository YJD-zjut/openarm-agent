"""J01 independent of reported judgment. Recompute pose and actual exposure."""
from pathlib import Path
from hashlib import sha256
import json,math,sys
from r02_core_trial_audit import audit_turn

def check(root):
    log,=root.glob('?'*32+'.jsonl')
    events=list(map(json.loads,log.read_bytes().splitlines()))
    def items(kind): return [e for e in events if e['kind']==kind]
    protocol,=items('joint_protocol')
    end,=items('joint_end')
    s=end['state']
    assert s['status']=='confirmed' and not s['locked']
    turns=[]
    for row in items('core_offer'):
        i=row['turn']
        report=audit_turn((root/f'{i}.wire').read_bytes(),(root/f'{i}.response').read_bytes(),
                          events,turn=i,offer=row)
        assert row['wire_sha256']==report['wire_sha256'] and report['accepted_response']
        assert bool(row['offered'])==(protocol['comparison']=='E3')
        turns.append(report)
    q=s['quat']
    # Target yaw zero, top-down xyzw = [1,0,0,0].
    angle=2*math.acos(min(1,abs(q[0])/math.hypot(*q)))
    err=math.dist(s['eef'],protocol['goal']['xyz_m'])
    trace=(root/'evaluation/trace.jsonl').read_bytes()
    assert len(trace.splitlines())==s['steps']
    return dict(run=root.name,arm=protocol['comparison'],steps=s['steps'],mm=err*1000,
                rad=angle,meets=err<=.002 and angle<=.045,
                tokens=sum(t['usage']['total_tokens'] for t in turns),
                active_s=(end['wall_ns']-protocol['wall_ns'])/1e9,
                trace=sha256(trace).hexdigest(),turns=turns)
if __name__=='__main__':
    print(json.dumps([check(Path(p)) for p in sys.argv[1:]],indent=2))
