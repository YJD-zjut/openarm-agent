"""Developer-only controls. Exact S005 verified prefix, same next target. No policy inputs."""
import json,sys,subprocess
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r06.reconcile import lines
from rua_r05.workspace import Session
from r03re_probe import Continuous,config,pins
from r01_shadow import Static

class Body(Continuous):
    worker_flags=('--r06-steady',)

def source(p):
    ev=lines(next(p.glob('?'*32+'.jsonl')))
    assert ev[-1]['kind']=='end'
    by={x['id']:x for x in ev}
    a=lines(p/'control/audit.jsonl')[1:11]
    assert len(a)==10 and a[-1]['start']==263 and a[-1]['end']==317
    for op in a:
        k=op['receipt']['execution']
        assert op['receipt']['status']=='segment_finished' and not op['errors'] and not op['receipt']['first']
        d,=[x['cmd'] for x in ev if x['kind']=='dispatch' and x['execution']==k]
        r,=[x['result'] for x in ev if x['kind']=='receipt' and x['result'].get('execution')==k]
        assert (op['error'],r['status'],r.get('reason')) in [('', 'motion_completed', ''),('endpoint_residual','partial','endpoint_residual')]
        assert d==op['cmd'] and r['status'] in ('partial','motion_completed')
        yield by[by[k]['decision']]['intent'],r,op

def waypoints(s,goal,seed,mode):
    arm=s.arm
    k=Static(arm.run/'actual.xml')
    q=np.array(arm.data['arm_q'])
    k.reset(k.d.qpos.copy())
    target=(np.array(goal['xyz']),Rotation.from_quat(goal['quat']))
    xyz,rot=k.fk(q)
    finish,mm,rad=k.ik(seed,target)
    print(json.dumps(dict(start=q.tolist(),seed=seed.tolist(),finish=finish.tolist(),mm=mm,rad=rad)))
    # Reuse local planning resolution. Unsolved targets do not yield paths.
    if mm>1 or rad>.01:raise ValueError('unresolved endpoint')
    for u in (.2,.4,.6,.8):
        if mode=='joint':
            pos,ori=k.fk((1-u)*q+u*finish)
        elif mode=='tcp':
            pos=(1-u)*xyz+u*target[0]
            ori=Rotation.from_rotvec(u*(target[1]*rot.inv()).as_rotvec())*rot
        else:raise ValueError(mode)
        yield dict(frame='world',xyz_m=pos.tolist(),orientation=dict(quat_xyzw=ori.as_quat().tolist()))

def run(s,p,mode):
    src=list(source(p))
    assert (s.arm.run/'actual.xml').read_bytes()==(p/'actual.xml').read_bytes()
    seed=np.array(s.arm.data['arm_q'],copy=True)
    s.source='replay'
    path='evaluation/trace.jsonl'
    ref=(p/path).read_bytes().splitlines()
    count=10 if mode=='recover' else 9
    for i,(a,r,op) in enumerate(src[:count]):
        observed=s.actor('prefix-'+str(i),a['name'],a['args'])
        print(i,observed['status'],observed.get('reason'),s.current()['steps'],flush=True)
        assert not s.unknown and not s.current()['locked']
        assert (observed['status'],observed.get('reason'))==(r['status'],r.get('reason'))
        assert s.current()['steps']==op['end']
        assert (s.arm.run/path).read_bytes().splitlines()==ref[:op['end']]
    s.event('matched_prefix',parent=p.name,steps=src[count-1][2]["end"])
    s.source='deterministic'
    a,_,op=src[-1]
    if mode in ('return','recover'):
        # Measured hand pose after the previous lift. No object pose used.
        k=Static(s.arm.run/'actual.xml')
        n=src[4][2]['end']
        assert n==161
        q=json.loads(ref[n-1])['state'][1:k.m.nq+1]
        k.reset(q)
        xyz,rot=k.fk(q[:7])
        via=[dict(frame='world',xyz_m=xyz.tolist(),orientation=dict(quat_xyzw=rot.as_quat().tolist()))]
    else:
        via=list(waypoints(s,op['cmd'],seed,mode))
    for i,args in enumerate([*via,a['args']]):
        r=s.actor('probe-'+str(i),'move',args)
        print(i,args,r['status'],r.get('reason'),s.current()['steps'],flush=True)
        if s.unknown or s.current()['locked'] or r['status']!='motion_completed':break

def main(tag):
    mode={'R08T001A':'tcp','R08T002':'joint','R08T003':'return','R08T004':'recover'}[tag]
    p=Path('runs/44406922289843c38a2b31e32a5bca22')
    list(source(p))
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(tag=tag,mode=mode,parent=p.name,code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    body=Body(config('R08Y',paced=True))
    try:
        print(body.run,flush=True)
        s=Session(body,'conditional')
        try:run(s,p,mode)
        finally:s.close()
    finally:body.close()
if __name__=='__main__':main(sys.argv[1])
