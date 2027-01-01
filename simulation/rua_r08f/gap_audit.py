"""F104 offline only. No stepping, no actuator, no inference or live observations."""
from collections import Counter
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import numpy as np
from model import make
from plan import PADS, mj, contact_name
from rua_r08m.chain_scope import at_pose, body_at
from .episode_check import check


def records(tag):
    base=Path(__file__).parent/('OF'+tag)
    h=json.loads((base/'report.json').read_bytes())
    d=Path('runs')/h['run']
    manifest={k:v for v,k in (l.split('  ',1) for l in
                              (base/'originals.sha256').read_text().splitlines())}
    def get(name):
        p=d/name
        raw=p.read_bytes()
        check(sha256(raw).hexdigest()==manifest[str(p)],name)
        return raw
    return h,d,get


def face_bound(m,s,pads,target):
    """Signed axial separation in the box frame (mm), lower bound when positive.

    Transform every vertex of each compiled finger mesh. A disjoint projection
    is sufficient to certify separation, not necessary. Neither zero nor a
    negative value is contact evidence. Never used in the actor or guard.
    """
    check(m.geom_type[target]==mj.mjtGeom.mjGEOM_BOX,'box')
    R=s.geom_xmat[target].reshape(3,3)
    out=[]
    for g in pads:
        k=m.geom_dataid[g]
        check(m.geom_type[g]==mj.mjtGeom.mjGEOM_MESH and k>=0,'mesh')
        start=m.mesh_vertadr[k]
        v=m.mesh_vert[start:start+m.mesh_vertnum[k]]
        y=v@(s.geom_xmat[g].reshape(3,3).T@R)+(s.geom_xpos[g]-s.geom_xpos[target])@R
        axis=np.maximum(-y.max(axis=0),y.min(axis=0))-m.geom_size[target]
        out.append(float(axis.max()*1000))
    return min(out)


def separation(tag):
    h,d,get=records(tag)
    m=make(json.loads(get('config.json')))
    s=mj.MjData(m)
    slot=json.loads(get('layout.json'))['block0']
    target,=[i for i in range(m.ngeom) if contact_name(m,i)=='block0']
    pads=[i for i in range(m.ngeom) if contact_name(m,i) in PADS]
    check(len(pads)==2,'finger geometry')
    def gap(q):
        s.qpos[:]=q
        mj.mj_forward(m,s)
        return face_bound(m,s,pads,target)
    stages=json.loads(get('stages.json'))
    solved=[r for r in map(json.loads,gzip.GzipFile(fileobj=BytesIO(get('solve.jsonl.gz'))))
            if r['target']=='block0']
    tail=solved[-1]
    support=[c for c in tail['contacts'] if c['role']=='table']
    hand=[c for c in tail['contacts'] if c['role']=='hand']
    result=dict(run=d.name,tag=tag,attempt=h['controller'][-1]['attempt'],stop=h['controller'][-1]['reason'],
        final_solve=tail['solve_s'],hand_gap_mm=[1000*c['gap_m'] for c in hand],
        table_gap_mm=[1000*c['gap_m'] for c in support],stage=tail['stage'])
    if tag=='099':
        check(result['stop']=='load_guard_stop' and tail['stage']=='carry_detour','load stop')
        result['both_fingers']=len({tuple(c['body']) for c in hand})==2
        result['first_table_since_detour_s']=next((r['solve_s'] for r in solved if
                      r['stage']=='carry_detour' and any(c['role']=='table' for c in r['contacts'])),None)
        result['note']='Unexpected table contact on carry is sufficient to trip original guard. Other causes not excluded.'
        return result
    k=next(i for i,r in enumerate(stages) if r['label']=='withdraw_vertical')
    stage=stages[k]
    release=stages[k-1]
    check(release['label']=='release' and stage['initial_time']==release['finished_time'] and
           'retiming' not in stage,'stage')
    with np.load(BytesIO(get('physics.npz'))) as motion:
        t=motion['time']
        pos=motion['qpos']
        ctrl=motion['ctrl']
    start=stage['initial_time']
    finish=min(stage.get('finished_time',tail['post_s']),start+stage['duration_ms']/1000)
    idx=np.flatnonzero((t>=start-1e-8)&(t<=finish+1e-8))
    check(len(idx)>0 and np.allclose(np.diff(t[idx]),.01,atol=1e-9,rtol=0),'cadence')
    before=int(np.searchsorted(t,start))-1
    check(0<=before and start-t[before]<=.010001,'prior')
    def replace(q,a,b=None):
        out=q.copy()
        out[9:16]=a
        if b is not None:out[16:18]=b
        return out
    def stats(xs):
        return dict(min_mm=min(xs),max_mm=max(xs),last_mm=xs[-1],n=len(xs))
    options=[]
    for k in (before,idx[0]):
        fixed=pos[k].copy()
        goal=np.array(stage['q_goal'])
        n=2+int(np.max(abs(fixed[9:16]-goal))/.015)
        def line(count):
            return stats([gap(replace(fixed,v)) for v in np.linspace(fixed[9:16],goal,count)])
        # Separate commanded joints from measured, with / without prop motion.
        same=[gap(replace(fixed,pos[i,9:16],pos[i,16:18])) for i in idx]
        commanded=[gap(replace(fixed,ctrl[i,8:15],ctrl[i,15])) for i in idx]
        options.append(dict(anchor_s=float(t[k]),coarse=line(n),dense=line(301),
             recorded_arm_frozen_prop=stats(same),commanded_arm_frozen_prop=stats(commanded)))
    actual=[gap(pos[i]) for i in idx]
    gjk=[]
    for i in idx:
        s.qpos[:]=pos[i]
        mj.mj_forward(m,s)
        gjk.append(min(1000*mj.mj_geomDistance(m,s,g,target,1.,None) for g in pads))
    zero_pairs=[dict(t=float(t[i]),mj_geomDistance_mm=g,box_face_bound_mm=z)
        for i,g,z in zip(idx,gjk,actual,strict=True) if g==0 and z>0]
    moving=[gap(replace(pos[i],ctrl[i,8:15],ctrl[i,15])) for i in idx]
    result.update(withdrawal_label=stage["label"],query_zeros_despite_separation=zero_pairs,start_s=start,observed_end_s=float(t[idx[-1]]),reconstructed=options,
          q_measured=stats(actual),q_commanded_measured_prop=stats(moving),
          joint_peak_rad=float(np.max(abs(pos[idx,9:16]-ctrl[idx,8:15]))),
          prop_displacement_mm=float(np.linalg.norm(pos[idx[-1],slot:slot+3]-pos[idx[0],slot:slot+3])*1000),
          note='First withdrawal. 10 ms qpos/ctrl are sampled near, not at, path origin. Static box-face projections give lower bounds if positive. Only saved solver contacts establish contact. The final solve and stop may refer to a later operation.')
    if tag=='098':
        check(result['stop']=='collision_stop','collision')
        result['collision_pairs']=json.loads(get('collision.json'))[1]
    return result


def route_series(tag):
    h,d,get=records(tag)
    m=make(json.loads(get('config.json')))
    rows=[]
    for c in json.loads(get('events.json'))['calls']:
        v=c['result']
        if c['tool']!='plan_tcp_route' or not v.get('goal_tcp_base_m'):continue
        sid=v['snapshot_id']
        src=json.loads(get(sid+'.json'))
        b=src['joint_state']['position']
        desc,start=body_at(m,b)
        goal=np.asarray(v['goal_tcp_base_m'])
        check(np.allclose(start[:3,3]+v['nominal_base_translation_m'],goal[:3,3],atol=1e-8,rtol=0),'goal')
        detail=at_pose(desc,goal)
        check(not (detail['outside_including_solver_tolerance'] and v['route_found']),'contradiction')
        rows.append(dict(turn=c['i'],sid=sid,goal=goal[:3,3].tolist(),checks=v['checks'],
                         found=v['route_found'],**detail))
    return dict(run=d.name,tag=tag,total=len(rows),outside=sum(x['outside_including_solver_tolerance'] for x in rows),
                found=sum(x['found'] for x in rows),requests=rows)


if __name__=='__main__':
    print(json.dumps(dict(offline=True,measurements=[separation(t) for t in ['097','098','099','101']],
                     bounds=[route_series(t) for t in ['099','100','102']]),indent=1,allow_nan=False))
