"""Matched S005 empty-hand control experiment. No model or controller fallback."""
from pathlib import Path
from hashlib import sha256
import gzip
import json
import os
import subprocess
import sys
from time import monotonic
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r08.route_probe import Body,Session,source,Static,pins,config
from rua_r08f.release import TRACE,LOAD,verify_boxes,read,lines,panda
from rua_r08f.tracking import PROFILE,require,matches,command
from rua_r08f.ledger import export,digest

ORIGINAL=Path('runs/44406922289843c38a2b31e32a5bca22')
PROJECTED=Path('runs/11b1082ea6a24c74b26ee5a2386e4683')
PARTS={'F015':5}


def parent():
    table=Path('rua_r08/results/R08S005/originals.sha256')
    hashes={k:v for v,k in (line.split('  ',1) for line in table.read_text().splitlines())}
    for x in (next(ORIGINAL.glob('?'*32+'.jsonl')),ORIGINAL/'actual.xml',ORIGINAL/TRACE,
              ORIGINAL/'control/audit.jsonl',ORIGINAL/LOAD):
        require(hashes[x.relative_to('runs').as_posix()]==digest(x),'source digest')
    verify_boxes(ORIGINAL/'actual.xml','R08Y')
    return list(source(ORIGINAL))


def plan(n,root,cmd):
    start=monotonic()
    frames=(ORIGINAL/TRACE).read_bytes().splitlines()
    k=Static(ORIGINAL/'actual.xml')
    state=np.array(json.loads(frames[262])['state'][1:k.m.nq+1])
    # Use exactly T002's FK reference for IK, and the true post-263 scene for collision.
    k.reset(k.d.qpos.copy())
    q0=state[:7]
    seed=np.array(json.loads(frames[9])['state'][1:8])
    target=(np.array(cmd['xyz']),Rotation.from_quat(cmd['quat']))
    q,mm,rad=k.ik(seed,target)
    require(mm<=1 and rad<=.01,'IK')
    k.reset(state)
    check=k.inspect([q0,q])
    require(check['hit_samples']==0,'privileged frozen diagnostic rejected')
    nodes=[]
    for i in range(1,n+1):
        u=i/n
        v=(1-u)*q0+u*q
        x,r=k.fk(v)
        pose=cmd if i==n else dict(xyz=x.tolist(),quat=r.as_quat().tolist())
        nodes.append(dict(q=v.tolist(),**pose))
    if n==5:
        # Same three declared targets as the T002 projection up to its first miss.
        rows=lines(PROJECTED/'control/audit.jsonl')[10:]
        require(len(rows)==3 and all(matches(r['cmd'],w) for r,w in zip(rows,nodes)),'T002 controls')
    return dict(profile=PROFILE,parent=ORIGINAL.name,run=root.name,method='robosuite JOINT_POSITION',
                static=check,q0=q0.tolist(),seed=seed.tolist(),nodes=nodes,ik_mm=mm,ik_rad=rad,
                planning_s=monotonic()-start,diagnostic_only=True)


class Joint(Body):
    worker_flags=PROFILE


def run(tag):
    require(os.environ['EVORUA_R08F_LOADS']=='by-slot' and __debug__,'audit flags')
    pins()
    src=parent()
    plan0=plan(PARTS[tag],Path('preflight'),src[-1][2]['cmd'])
    with Path('runs/g-attempt-R08'+tag).open('x') as f:
        json.dump(dict(tag=tag,parent=ORIGINAL.name,parts=PARTS[tag],role='deterministic',
            requests=0,code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=Joint(config('R08Y',paced=True))
    try:
        require((b.run/'actual.xml').read_bytes()==(ORIGINAL/'actual.xml').read_bytes(),'XML')
        s=Session(b,'conditional')
        try:
            ref=(ORIGINAL/TRACE).read_bytes().splitlines()
            s.source='replay'
            for i,(intent,prior,op) in enumerate(src[:9]):
                actual=s.actor('prefix-'+str(i),intent['name'],intent['args'])
                require(not s.unknown and not s.current()['locked'] and
                    (actual['status'],actual.get('reason'))==(prior['status'],prior.get('reason')) and
                    s.current()['steps']==op['end'] and lines(b.run/'control/audit.jsonl')[-1]['cmd']==op['cmd']
                    and (b.run/TRACE).read_bytes().splitlines()==ref[:op['end']],'prefix')
            require(s.current()['steps']==263 and s.current()['contact_checks']['empty'] and
                    np.array_equal(b.data['arm_q'],plan0['q0']),'cut')
            with (b.run/'joint-comparison.json').open('x') as h:
                json.dump(dict(plan0,run=b.run.name),h,allow_nan=False)
            s.event('matched_prefix',parent=ORIGINAL.name,steps=263,controller=plan0['method'])
            s.source='deterministic'
            for i,node in enumerate(plan0['nodes']):
                args=src[-1][0]['args'] if i==PARTS[tag]-1 else dict(
                    frame='world',xyz_m=node['xyz'],orientation=dict(quat_xyzw=node['quat']))
                got=s.actor('probe-'+str(i),'move',args)
                print(i,got['status'],got.get('reason'),s.current()['steps'],flush=True)
                if s.unknown or s.current()['locked'] or got['status']!='motion_completed':
                    break
        finally:s.close()
    finally:b.close()


def properties(p,goal,stop):
    trace=lines(p/TRACE)
    audits=lines(p/'control/audit.jsonl')
    metrics=[]
    for row in audits[10:stop]:
        end=row['end46']
        q=np.array(trace[row['end']-1]['state'][1:8])
        def error(cmd):
            return dict(mm=np.linalg.norm(np.subtract(end['eef'],cmd['xyz']))*1000,
                        rad=(Rotation.from_quat(cmd['quat'])*Rotation.from_quat(end['quat']).inv()).magnitude())
        metrics.append(dict(step=row['end'],q4=q[3],err=error(row['cmd']),final_err=error(goal),
                            reason=row['error'],status=row['receipt']['status']))
    return metrics


def report(tag):
    job=Path('runs/r08-jobs/R08'+tag)
    root=Path('runs')/Path((job/'log').read_text().splitlines()[0]).name
    ev,ops=read(root)
    require(not ev[-1]['unknown'] and not ev[-1]['locked'],'quarantined or unverified')
    linked=panda(ev,ops)
    src=parent()
    goal=src[-1][2]['cmd']
    trace=lines(root/TRACE)
    path=json.loads((root/'joint-comparison.json').read_text())
    new=ops[10:]
    require(0<len(new)<=len(path['nodes']) and len(linked)==len(ops)-1,'path')
    require((root/TRACE).read_bytes().splitlines()[:263]==(ORIGINAL/TRACE).read_bytes().splitlines()[:263]
        ==(PROJECTED/TRACE).read_bytes().splitlines()[:263],'baseline')
    require(all(r['receipt']['status']=='segment_finished' and not r['errors'] and
            not r['receipt']['first'] and r['end46']['empty'] and matches(r['cmd'],node) and
            (not r['error'] or (r is new[-1] and r['error']=='endpoint_residual'))
            for r,node in zip(new,path['nodes'])),'audit')
    ctrl=lines(root/'evaluation/joint-control.jsonl')
    clock=[x for x in lines(root/'clock.jsonl') if x['kind']=='input' and x['step']>263]
    require(len(ctrl)==len(trace)-263==len(clock)==new[-1]['end']-263,'coverage')
    err=[]
    for index,(c,t,cc) in enumerate(zip(ctrl,trace[263:],clock),264):
        o=new[c['index']]
        q=path['nodes'][c['index']]['q']
        require(c['execution']==o['receipt']['execution'] and o['start']<index<=o['end'] and
                c['goal']==q and c['before']==trace[index-2]['state'][1:8] and c['after']==t['state'][1:8]
                and c['input']+[-1.]==t['u']==cc['u'] and cc['step']==t['step']==index and
                abs(c['post_s']-.05*index)<1e-8 and
                np.array_equal(command(c['before'],q,c['range_rad']),c['input']),'sample')
        err.append(np.abs(np.array(c['before'])+np.array(c['input'])*c['range_rad']-c['setpoint']).max())
    require(max(err)<1e-10,'joint target interpretation')
    for slot in (LOAD,'evaluation/loads-21.jsonl.gz'):
        with gzip.open(root/slot) as f:
            loads=list(map(json.loads,f))
        require(len(loads)==len(trace)*25 and all(abs(z['post_s']-(i+1)*.002)<1e-8
                for i,z in enumerate(loads)),'load coverage')
    with gzip.open(ORIGINAL/LOAD) as h, gzip.open(root/LOAD) as f:
        require([next(f) for _ in range(263*25)]==[next(h) for _ in range(263*25)],'force prefix')
    k=Static(root/'actual.xml')
    base=np.array(trace[262]['state'][1:k.m.nq+1])
    k.reset(base)
    q=np.array([x['state'][1:8] for x in trace[262:]])
    d=np.array(path['nodes'][-1]['q'])-q[0]
    projected=np.outer(np.clip((q-q[0])@d/(d@d),0,1),d)+q[0]
    result=dict(run=root.name,total_steps=len(trace),prefix=263,requested=goal,segments=len(new),
        tracking_steps=len(ctrl),model_calls=0,static=path['static'],planning_s=path['planning_s'],
        controller=path['method'],peak_setpoint_err_rad=max(err),
        max_distance_joint_line_rad=np.max(np.linalg.norm(projected-q,axis=1)),
        min_joint_margin_rad=float(min((q-k.lo).min(),(k.hi-q).min())),
        last_goal_requested=new[-1]['cmd']==goal,last_goal_confirmed=(new[-1]['cmd']==goal and not new[-1]['error']),
        actual=properties(root,goal,None),direct=properties(ORIGINAL,goal,11),
        projected_osc=properties(PROJECTED,goal,13),elapsed_s=(ev[-1]['wall_ns']-next(x['wall_ns'] for x in ev if 'wall_ns' in x))/1e9)
    print(json.dumps(result['actual'],indent=1),flush=True)
    dest=Path('rua_r08f')/tag
    dest.mkdir()
    result['archive']=export(root,[Path('runs/g-attempt-R08'+tag),job/'log'],dest,
                           {root/'evaluation/joint-control.jsonl'})
    (dest/'physics.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    if sys.argv[1]=='report':report(sys.argv[2])
    else:run(sys.argv[1])
