"""SF270 controlled support descent only. Never restore state or replay an unknown."""
from hashlib import sha256
from pathlib import Path
import json,math,os,subprocess,sys
import numpy as np
from .carry_pair import (Body,ReplaySession,pins,config,verify_boxes,lines,read,check,
                         audit_tail,panda,placement,TRACE,run_dir,replay_prefix,HELD)
from .release import LOAD
from .approach_review import sealed


class Profile(Body):
    worker_flags=('--r06-steady','--r08f-ora-level','--r08f-ora-hold')


class Descent(Profile):
    worker_flags=Profile.worker_flags+('--r08f-ora-descent',)


class Full(Profile):
    worker_flags=Profile.worker_flags+('--r08f-full-lower',)


CASES={'R08F274':Profile,'R08F275':Descent,'R08F285':Full}


def parent():
    p=run_dir('SF270')
    fixed=sealed(p,Path('rua_r08f/F270'))
    for name in (next(p.glob('?'*32+'.jsonl')).name,'actual.xml','source.xml',
                 'control/audit.jsonl','evaluation/a11.jsonl','clock.jsonl',
                 're_window.json',TRACE,LOAD):
        fixed(name)
    verify_boxes(p/'actual.xml','R08Z')
    ev,a=read(p)
    check(ev[-1]['locked'] and not ev[-1]['unknown'] and len(panda(ev,a))==7,'source')
    x=a[-1]
    check(len(a)==8 and x['receipt']['status']=='segment_finished'
          and x['start']==121 and x['end']==175 and x['error']=='endpoint_residual'
          and x['cmd']['until_support'] and x['cmd']['xyz']==[.163,-.171,.02],'source boundary')
    return p,{r['id']:r for r in ev},a


def contrast(s,tag,cmd):
    def act(label,name,**args):
        r=s.actor(label,name,args)
        print(label,r['status'],r.get('reason'),s.unknown,flush=True)
        if s.unknown or r['status']!='motion_completed':
            return False
        x=s.current()
        return not x['locked'] and x['status']=='confirmed'
    # Use the previous R08 split at 1/2 or the unchanged direct request.
    target=cmd['xyz']
    if CASES[tag] is Profile:
        mid=np.mean([s.current()['eef'],target],axis=0).tolist()
        if not act('mid','lower_until_support',xyz_m=mid,orientation=dict(quat_xyzw=cmd['quat'])):
            return
    if s.current()['contact_checks']==HELD:
        if not act('goal','lower_until_support',xyz_m=target,orientation=dict(quat_xyzw=cmd['quat'])):
            return
    facts=s.current()['contact_checks']
    if not facts['supported'] or facts['empty']:
        return
    if not act('open','gripper',command='open',drive_steps=15,release_continuity='hand_or_table'):
        return
    x=s.current()
    if x['contact_checks']['empty']:
        xyz=list(x['eef'])
        xyz[2]+=.10
        act('withdraw','move',frame='world',xyz_m=xyz,orientation=dict(quat_xyzw=x['quat']))


def run(tag):
    check(os.environ.get('EVORUA_R08F_LOADS')=='by-slot','load mode')
    cls=CASES[tag]
    root,by,a=parent()
    pins()
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=root.name,model_calls=0,tag=tag,role='developer',
            code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=cls(config('R08Z',paced=True))
    try:
        s=ReplaySession(b,'conditional')
        try:
            replay_prefix(s,root,by,a)
            s.event('matched_before_descent',tag=tag,source=root.name,steps=121)
            contrast(s,tag,a[-1]['cmd'])
        finally:
            s.close()
    finally:
        b.close()
    return b.run


def path(root,stop,goal):
    """Post-step FK and J(q)dq from the sealed state vector. No controller input."""
    from .free_osc import mj,body
    m=body((root/'source.xml').read_bytes())
    d=mj.MjData(m)
    j=m.site('gripper0_grip_site').id
    real=mj.MjModel.from_xml_path(str(root/'actual.xml'))
    check((real.nq,real.nv,real.na)==(58,51,0),'trace layout')
    trace=lines(root/TRACE)
    jac=np.zeros((6,m.nv))
    out=[]
    for r in trace[120:stop]:
        z=r['state']
        check(len(z)==1+real.nq+real.nv,'trace state')
        d.qpos[:]=z[1:10]
        mj.mj_fwdPosition(m,d)
        mj.mj_jacSite(m,d,jac[:3],jac[3:],j)
        velocity=jac[:3]@z[1+real.nq:10+real.nq]
        tcp=d.site_xpos[j]
        sv=np.linalg.svd(jac[:,:7],compute_uv=False)
        out.append(dict(step=r['step'],fk_mm=(tcp*1000).tolist(),velocity_mm_s=(velocity*1000).tolist(),
             drift_xy_mm=math.dist(goal[:2],tcp[:2])*1000,to_goal_mm=math.dist(goal,tcp)*1000,
             min_singular_mixed_units=float(sv[-1]),translation=r['u'][:3]))
    return dict(first=out[0],last=out[-1],max_drift=max(out,key=lambda x:x['drift_xy_mm']),
                worst_condition=min(out,key=lambda x:x['min_singular_mixed_units']),samples=out)


def score(p):
    root,_,a=parent()
    ev,b=read(p)
    tag,=[r['tag'] for r in ev if r['kind']=='matched_before_descent']
    trace=(p/TRACE).read_bytes().splitlines(keepends=True)
    check(trace[:121]==(root/TRACE).read_bytes().splitlines(keepends=True)[:121],'trace')
    check([o['cmd'] for o in b[:7]]==[o['cmd'] for o in a[:7]],'prefix commands')
    q=audit_tail(ev,b) if ev[-1]['unknown'] else None
    if not q:panda(ev,b)
    closed=b[:-1] if q else b
    check(ev[-1]['kind']=='end' and len(trace)>=closed[-1]['end'],'boundary')
    refs=[v for v in lines(p/'clock.jsonl') if v['kind']=='ora_descent']
    check([v['execution'] for v in refs]==([b[7]['receipt']['execution']] if CASES[tag] is Descent else []),
          'adapter')
    cmd=a[-1]['cmd']
    monitor=[v for v in lines(p/'clock.jsonl') if v['kind']=='full_lower']
    if CASES[tag] is Full:
        x=b[7]
        check(all(v['execution']==x['receipt']['execution'] and v['saturation']['substeps']==25
                  for v in monitor),'torque accounting')
        if x['receipt']['status']=='segment_finished':
            check([v['step'] for v in monitor]==list(range(122,x['end']+1)),'interval')
    else:
        check(not monitor,'unexpected full matrix')
    if CASES[tag] is not Profile:
        check(cmd==b[7]['cmd'],'goal changed')
    else:
        start,=[r['eef'] for r in lines(p/'clock.jsonl') if r['kind']=='sample' and r['step']==121]
        mid=np.mean([start,cmd['xyz']],axis=0).tolist()
        check(b[7]['cmd']==dict(cmd,xyz=mid),'midpoint')
        if len(b)>8 and b[8]['cmd'].get('until_support'):
            check(b[8]['cmd']==cmd,'final goal')
    closed_keys={r['receipt']['execution'] for r in closed}
    rows=[r for r in lines(p/'evaluation/a11.jsonl') if r['key'][0] in closed_keys]
    rows=rows[next(i for i,r in enumerate(rows) if r['terminal']):]
    check(rows[-1]['terminal'] and rows[-1]['key'][0]==closed[-1]['receipt']['execution'],'terminal')
    stop=max([121]+[x['end'] for x in closed[7:] if x['cmd'].get('until_support')])
    measured=path(p,stop,cmd['xyz'])
    check(all(max(map(abs,r['translation']))<=.24000001 for r in measured['samples'][1:]),'pace')
    return dict(run=p.name,tag=tag,source=root.name,trace_through_121=sha256(b''.join(trace[:121])).hexdigest(),
        **({'matrix_monitor':monitor} if monitor else {}),
        quarantine=q,reference=refs,original=path(root,175,cmd['xyz']),descent=measured,
        confirmed_steps=closed[-1]['end'],locked=ev[-1]['locked'],confirmed=placement(rows,19),
        yellow_end=rows[-1]['objects']['19']['xyz'],last_tcp=rows[-1]['tcp'],last_fingers=rows[-1]['fingers'],
        blue_drift_mm=max(math.dist(rows[0]['objects']['21']['xyz'],r['objects']['21']['xyz']) for r in rows)*1000,
        actions=[dict(action=o['action'],cmd=o['cmd'],steps=[o['start'],o['end']],
                 status=o['receipt']['status'],first=o['receipt']['first'],error=o['error']) for o in b[7:]],
        scope='Deterministic diagnostic only. J combines metres and radians. No cause inferred from its singular values.')


if __name__=='__main__':
    if sys.argv[1]=='score':
        print(json.dumps(score(Path(sys.argv[2])),indent=2,allow_nan=False))
    else:
        job=Path(os.environ['R04_OUTPUT'])
        check(job.name==sys.argv[1] and not (job/'report.json').exists(),'job')
        result=score(run(job.name))
        with (job/'report.json').open('x') as dest:
            json.dump(result,dest,indent=2,allow_nan=False)
            dest.write('\n')
