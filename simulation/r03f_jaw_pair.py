"""Separate instances, two existing hold periods vs same first two periods of opening."""
from r03f_exit import Probe,Feedback,config,pins,load,replay,root,events
from r03f_free import Meter,TASK
from r03f_opportunity import replay as reconstruct
import sys,json
CASES={'FS49':'FS32','FS50':'FS37'}

def prefix(s,base):
    hist=events(base)
    if hist[-1]['kind']!='end' or hist[-1]['locked'] or hist[-1]['unknown']:raise ValueError('bad source')
    d=root/base
    rows=list(map(json.loads,(d/'control/audit.jsonl').read_bytes().splitlines()))
    if any(r['error'] or r['errors'] or r['receipt']['status']!='segment_finished' for r in rows):
        raise ValueError('source not confirmed')
    cut=next(i for i,r in enumerate(rows) if (r['cmd'] or {}).get('grip')==-1)
    n=sum(r['receipt']['steps'] for r in rows[:cut])
    if base=='FS32':
        z,high=replay(s,'ES10')
        s.source='deterministic'
        r=s.actor('touch','lower_until_support',dict(xyz_m=[*high[:2],z],yaw_world_rad=0.))
        if r['status']!='motion_completed':raise RuntimeError('touch interrupted')
    elif base=='FS37':
        reconstruct(s,TASK.replace('tall orange-red bottle with the light gray cap','blue cube'))
    else:raise ValueError('not registered')
    path='evaluation/trace.jsonl'
    if (s.arm.run/path).read_bytes()!=b''.join((d/path).read_bytes().splitlines(True)[:n]):
        raise RuntimeError('prefix mismatch')
    b=s.current()
    if (s.unknown or b['locked'] or b['steps']!=n or b['status']!='confirmed'
        or b['contact_checks']!=dict(empty=False,opposed_recent=True,supported=True)):
        raise RuntimeError('value at handoff')
    s.event('paired_boundary',parent=base,step=n)
    s.source='deterministic'
    r=s.actor('matched_hold','maintain_pose',dict(reference='current_state',steps=2))
    print('matched_hold',r['status'],r.get('reason'),flush=True)

def main(tag):
    base=CASES[tag]
    pins()
    body=(Probe if base=='FS32' else Meter)(config('E02',paced=True))
    try:
        s=Feedback(body,'conditional')
        try:prefix(s,base)
        finally:s.close()
    finally:body.close()

if __name__=='__main__':main(sys.argv[1])
