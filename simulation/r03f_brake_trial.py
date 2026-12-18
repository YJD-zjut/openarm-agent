"""Compare two-step measured hold. Never resume an interrupted session."""
import sys,json
from r03f_motion import Feedback
from r03f_evidence import root,events
from r03e_prefix import Body,config,pins,issue
from r01_a11_score import read

class Damped(Body):
    worker_flags=('--fs-hold-375',)

class Handoff(Body):
    worker_flags=('--fs-handoff-375',)

def branch(s,tag):
    d=root/tag
    log=events(tag)
    cmds=[e['cmd'] for e in log if e['kind']=='dispatch'][:4 if tag=='FS06' else 5]
    audit=read(d/'control/audit.jsonl')[:len(cmds)+1]
    if (log[-1]['unknown'] or cmds!=[a['cmd'] for a in audit[1:]] or
        any(a['error'] or a['errors'] or a['receipt']['status']!='segment_finished' for a in audit)):
        raise ValueError('unconfirmed prefix')
    s.source='replay'
    for j,c in enumerate(cmds):
        if c==dict(grip=1):issue(s,str(j),'gripper',command='close')
        elif set(c)=={'xyz','quat','motion_criteria'} and c['quat']==[1.,0.,0.,6.123233995736766e-17]:
            issue(s,str(j),'move',frame='world',xyz_m=c['xyz'],yaw_world_rad=0.,motion_criteria=c['motion_criteria'])
        else:raise ValueError('unsupported')
    path='evaluation/trace.jsonl'
    t=(s.arm.run/path).read_bytes()
    n=sum(a['receipt']['steps'] for a in audit)
    if not (d/path).read_bytes().startswith(t) or len(t.splitlines())!=n:raise RuntimeError('prefix')
    s.event('matched_prefix',parent=tag,steps=n)
    s.source='deterministic'
    r=s.actor('hold','maintain_pose',dict(reference='current_state',steps=2))
    print(r['status'],r.get('reason'),flush=True)

if __name__=='__main__':
    tag,mode=sys.argv[1:]
    if tag not in ('FS06','FS09'):raise ValueError(tag)
    pins()
    b={'original':Body,'damped':Damped,'handoff':Handoff}[mode](config('E02' if tag=='FS06' else 'E05'))
    try:
        s=Feedback(b,'conditional')
        try:branch(s,tag)
        finally:s.close()
    finally:b.close()
