"""Matched S005 / F014 empty-hand control experiment. No model or controller fallback."""
from pathlib import Path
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
from rua_r08f.tracking import SOURCES,require,matches,command
from rua_r08f.ledger import export,digest

ORIGINAL=Path('runs/44406922289843c38a2b31e32a5bca22')
PROJECTED=Path('runs/11b1082ea6a24c74b26ee5a2386e4683')
CASES={'F015':('R08Y',5),'F016':('R08Z',14)}


def inputs(tag):
    scene,n=CASES[tag]
    profile,run,first,cut=SOURCES[scene]
    ref=Path('runs')/run
    if scene=='R08Y':
        seq=parent()
        return scene,n,profile,ref,first,cut,seq[:-1],seq[-1][0]['args'],seq[-1][2]['cmd']
    # Only consult a fully accounted, issued early command, never the missing suffix.
    hashes={k:v for v,k in (line.split('  ',1) for line in
                 Path('rua_r08f/F014/originals.sha256').read_text().splitlines())}
    events=next(ref.glob('?'*32+'.jsonl'))
    for file in (events,ref/'control/audit.jsonl',ref/'actual.xml',ref/TRACE,ref/LOAD):
        require(hashes[file.relative_to('runs').as_posix()]==digest(file),'F014 source')
    verify_boxes(ref/'actual.xml',scene)
    ev=lines(events)
    op=lines(ref/'control/audit.jsonl')[first]
    key=op['receipt']['execution']
    idx={x['id']:x for x in ev}
    intent=idx[idx[key]['decision']]['intent']
    d,=[e for e in ev if e['kind']=='dispatch' and e['execution']==key]
    require(intent['name']=='move' and op['start']==cut and op['cmd']==d['cmd'] and
            op['error']=='endpoint_residual' and op['receipt']['status']=='segment_finished','original command')
    return scene,n,profile,ref,first,cut,[],intent['args'],op['cmd']


def candidates(k,q0,target):
    # Probe both signs within the wrist range, including every rejected solution.
    results=[]
    for angle in (q0[-1],.7*k.lo[-1],.7*k.hi[-1]):
        seed=q0.copy()
        seed[-1]=angle
        q,mm,rad=k.ik(seed,target)
        hits=k.inspect([q0,q])
        results.append(dict(seed=seed.tolist(),q=q.tolist(),mm=mm,rad=rad,static=hits,
                            valid=bool(mm<=1 and rad<=.01 and hits['hit_samples']==0)))
    return results


def parent():
    table=Path('rua_r08/results/R08S005/originals.sha256')
    hashes={k:v for v,k in (line.split('  ',1) for line in table.read_text().splitlines())}
    for x in (next(ORIGINAL.glob('?'*32+'.jsonl')),ORIGINAL/'actual.xml',ORIGINAL/TRACE,
              ORIGINAL/'control/audit.jsonl',ORIGINAL/LOAD):
        require(hashes[x.relative_to('runs').as_posix()]==digest(x),'source digest')
    verify_boxes(ORIGINAL/'actual.xml','R08Y')
    return list(source(ORIGINAL))


def plan(tag,root,cmd):
    scene,n=CASES[tag]
    profile,parent_id,first,cut=SOURCES[scene]
    ref=Path("runs")/parent_id
    start=monotonic()
    frames=(ref/TRACE).read_bytes().splitlines()
    k=Static(ref/'actual.xml')
    state=np.array(json.loads(frames[cut-1])['state'][1:k.m.nq+1])
    # Retain T002 FK for the old control, inspect at each real frozen state.
    k.reset(k.d.qpos.copy())
    q0=state[:7]
    seed=np.array(json.loads(frames[9])['state'][1:8])
    target=(np.array(cmd['xyz']),Rotation.from_quat(cmd['quat']))
    tries=[]
    if scene=='R08Z':
        k.reset(state)
        tries=candidates(k,q0,target)
        chosen=min((r for r in tries if r['valid']),key=lambda r:r['static']['length_rad'])
        seed=np.array(chosen['seed'])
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
    if scene=='R08Y' and n==5:
        # Same three declared targets as the T002 projection up to its first miss.
        rows=lines(PROJECTED/'control/audit.jsonl')[10:]
        require(len(rows)==3 and all(matches(r['cmd'],w) for r,w in zip(rows,nodes)),'T002 controls')
    return dict(profile=profile,parent=parent_id,candidates=tries,run=root.name,method='robosuite JOINT_POSITION',
                static=check,q0=q0.tolist(),seed=seed.tolist(),nodes=nodes,ik_mm=mm,ik_rad=rad,
                planning_s=monotonic()-start,diagnostic_only=True)


def run(tag):
    require(os.environ['EVORUA_R08F_LOADS']=='by-slot' and __debug__,'audit flags')
    pins()
    scene,n,profile,reference,first,cut,src,final,cmd=inputs(tag)
    plan0=plan(tag,Path('preflight'),cmd)
    class Joint(Body):
        worker_flags=profile
    with Path('runs/g-attempt-R08'+tag).open('x') as f:
        json.dump(dict(tag=tag,parent=reference.name,parts=n,role='deterministic',
            requests=0,code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=Joint(config(scene,paced=True))
    try:
        require((b.run/'actual.xml').read_bytes()==(reference/'actual.xml').read_bytes(),'XML')
        s=Session(b,'conditional')
        try:
            ref=(reference/TRACE).read_bytes().splitlines()
            s.source='replay'
            for i,(intent,prior,op) in enumerate(src):
                actual=s.actor('prefix-'+str(i),intent['name'],intent['args'])
                require(not s.unknown and not s.current()['locked'] and
                    (actual['status'],actual.get('reason'))==(prior['status'],prior.get('reason')) and
                    s.current()['steps']==op['end'] and lines(b.run/'control/audit.jsonl')[-1]['cmd']==op['cmd']
                    and (b.run/TRACE).read_bytes().splitlines()==ref[:op['end']],'prefix')
            require((b.run/TRACE).read_bytes().splitlines()==ref[:cut] and
                    s.current()['steps']==cut and s.current()['contact_checks']['empty'] and
                    np.array_equal(b.data['arm_q'],plan0['q0']),'cut')
            with (b.run/'joint-comparison.json').open('x') as h:
                json.dump(dict(plan0,run=b.run.name),h,allow_nan=False)
            s.event('matched_prefix',parent=reference.name,steps=cut,controller=plan0['method'])
            s.source='deterministic'
            for i,node in enumerate(plan0['nodes']):
                args=final if i==n-1 else dict(
                    frame='world',xyz_m=node['xyz'],orientation=dict(quat_xyzw=node['quat']))
                got=s.actor('probe-'+str(i),'move',args)
                print(i,got['status'],got.get('reason'),s.current()['steps'],flush=True)
                if s.unknown or s.current()['locked'] or got['status']!='motion_completed':
                    break
        finally:s.close()
    finally:b.close()


def properties(p,goal,stop,first=10):
    trace=lines(p/TRACE)
    audits=lines(p/'control/audit.jsonl')
    metrics=[]
    for row in audits[first:stop]:
        end=row['end46']
        q=np.array(trace[row['end']-1]['state'][1:8])
        def error(cmd):
            return dict(mm=np.linalg.norm(np.subtract(end['eef'],cmd['xyz']))*1000,
                        rad=(Rotation.from_quat(cmd['quat'])*Rotation.from_quat(end['quat']).inv()).magnitude())
        metrics.append(dict(step=row['end'],q4=q[3],q7=q[6],err=error(row['cmd']),final_err=error(goal),
                            reason=row['error'],status=row['receipt']['status']))
    return metrics


def report(tag):
    job=Path('runs/r08-jobs/R08'+tag)
    root=Path('runs')/Path((job/'log').read_text().splitlines()[0]).name
    ev,ops=read(root)
    require(not ev[-1]['unknown'] and not ev[-1]['locked'],'quarantined or unverified')
    linked=panda(ev,ops)
    scene,n,profile,reference,first,cut,src,final,goal=inputs(tag)
    trace=lines(root/TRACE)
    path=json.loads((root/'joint-comparison.json').read_text())
    new=ops[first:]
    require(0<len(new)<=len(path['nodes']) and len(linked)==len(ops)-1,'path')
    require((root/TRACE).read_bytes().splitlines()[:cut]==(reference/TRACE).read_bytes().splitlines()[:cut],'baseline')
    if scene=='R08Y':
        require((root/TRACE).read_bytes().splitlines()[:cut]==(PROJECTED/TRACE).read_bytes().splitlines()[:cut],'projection')
    require(all(r['receipt']['status']=='segment_finished' and not r['errors'] and
            not r['receipt']['first'] and r['end46']['empty'] and matches(r['cmd'],node) and
            (not r['error'] or (r is new[-1] and r['error']=='endpoint_residual'))
            for r,node in zip(new,path['nodes'])),'audit')
    ctrl=lines(root/'evaluation/joint-control.jsonl')
    clock=[x for x in lines(root/'clock.jsonl') if x['kind']=='input' and x['step']>cut]
    require(len(ctrl)==len(trace)-cut==len(clock)==new[-1]['end']-cut,'coverage')
    err=[]
    for index,(c,t,cc) in enumerate(zip(ctrl,trace[cut:],clock),cut+1):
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
    with gzip.open(reference/LOAD) as h, gzip.open(root/LOAD) as f:
        require([next(f) for _ in range(cut*25)]==[next(h) for _ in range(cut*25)],'force prefix')
    k=Static(root/'actual.xml')
    base=np.array(trace[cut-1]['state'][1:k.m.nq+1])
    k.reset(base)
    q=np.array([x['state'][1:8] for x in trace[cut-1:]])
    d=np.array(path['nodes'][-1]['q'])-q[0]
    projected=np.outer(np.clip((q-q[0])@d/(d@d),0,1),d)+q[0]
    result=dict(run=root.name,total_steps=len(trace),prefix=cut,candidates=path.get("candidates",[]),requested=goal,segments=len(new),
        tracking_steps=len(ctrl),model_calls=0,static=path['static'],planning_s=path['planning_s'],
        controller=path['method'],peak_setpoint_err_rad=max(err),
        max_distance_joint_line_rad=np.max(np.linalg.norm(projected-q,axis=1)),
        min_joint_margin_rad=float(min((q-k.lo).min(),(k.hi-q).min())),
        last_goal_requested=new[-1]['cmd']==goal,last_goal_confirmed=(new[-1]['cmd']==goal and not new[-1]['error']),
        actual=properties(root,goal,None,first),direct=properties(reference,goal,first+1,first),
        projected_osc=properties(PROJECTED,goal,13) if scene=="R08Y" else None,elapsed_s=(ev[-1]['wall_ns']-next(x['wall_ns'] for x in ev if 'wall_ns' in x))/1e9)
    print(json.dumps(result['actual'],indent=1),flush=True)
    dest=Path('rua_r08f')/tag
    dest.mkdir()
    result['archive']=export(root,[Path('runs/g-attempt-R08'+tag),job/'log'],dest,
                           {root/'evaluation/joint-control.jsonl'})
    (dest/'physics.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    if sys.argv[1]=='report':report(sys.argv[2])
    else:run(sys.argv[1])
