"""F333/334. Re-evaluate sealed relative requests. No controller or simulator step."""
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
from time import monotonic_ns
import numpy as np
from backend import target
from model import make
from plan import mj,fk,Planner
from rua_r08m.foundation.path import search
from rua_r08m.foundation.upstream import Chain
from .gap_audit import records


def check(m,arm,poses,start,command):
    """Arm state is exact. Bracket independently sampled free-object poses."""
    d=mj.MjData(m)
    d.qpos[:18]=arm
    d.qpos[18:]=poses
    mj.mj_forward(m,d)
    difference=float(np.max(np.abs(start-fk(d))))
    goal=target(start,command)
    q0=d.qpos[9:16].copy()
    p=Planner(m)
    q=p.ik(goal,q0)
    contacts=[] if q is None else p.check(d,[q0,q])
    original='ik_unreachable' if q is None else 'planned collision' if contacts else 'completed'
    begin=monotonic_ns()
    waypoints,checks=search(SimpleNamespace(m=m,d=d,planner=p),goal)
    elapsed=monotonic_ns()-begin
    chain=Chain(m)
    sols=chain.solutions(goal,q0)
    clear=[v for v in sols if not p.check(d,[q0,np.asarray(v['q'])])]
    result=dict(original=original,contacts=contacts,kdl_valid=len(sols),
                kdl_clear=len(clear),trials=len(checks),fk_check=chain.fk_diff,
                start_fk_difference=difference,route_ns=elapsed,route_found=bool(waypoints))
    if waypoints:
        qs=np.asarray(waypoints)
        assert np.array_equal(qs[0],q0) and not p.check(d,qs)
        final=chain.pose(qs[-1])
        from scipy.spatial.transform import Rotation
        position=float(np.linalg.norm(final[:3,3]-goal[:3,3]))
        angle=float(Rotation.from_matrix(final[:3,:3]@goal[:3,:3].T).magnitude())
        assert np.hypot(position,.16*angle)<.0001
        result.update(method=checks[-1]['source'],path=checks[-1]['status'],
                      q_rad=qs.tolist(),waypoints=len(qs),error_mm=1000*position,angle_rad=angle)
    assert d.time==0 and np.array_equal(d.qpos[:18],arm)
    return result


def review():
    h,d,get=records('330')
    m=make(json.loads(get('config.json')))
    ops=json.loads(get('operations.json'))
    physics=np.load(io.BytesIO(get('physics.npz')),allow_pickle=False)
    time=physics['time']
    qpos=physics['qpos']
    rows=[]
    for op in ops:
        if op['tool']!='execute_robot_action':continue
        a=op['intent']
        assert a['action']=='move_relative'
        v=op['actual_before']
        n=op['operation_number']
        assert v['run_id']==d.name and v['operation_number']==a['after_operation']==n-1
        start=np.array(v['tcp_pose']['T_base_tcp'])
        arm=v['joint_state']['position']
        assert len(arm)==18
        assert v['joint_state']['name']==[m.joint(i).name for i in range(18)]
        t=v['sim_time']
        lo=np.searchsorted(time,t,side='right')-1
        hi=np.searchsorted(time,t)
        assert 0<=lo<=hi<len(time)
        results=[check(m,arm,qpos[k,18:],start,a) for k in (lo,hi)]
        original=op.get('reason') or op['status']
        rows.append(dict(attempt=op['attempt_id'],op=n,translation_m=a['translation_m'],
              rotation_rad=a['rotation_vector_rad'],frame=a['frame'],start_s=t,
              neighbours_s=[time[lo],time[hi]],max_pose_component_span=float(
                  np.max(np.abs(qpos[lo,18:]-qpos[hi,18:]))),recorded=original,
              both_reproduce=all(r['original']==original for r in results),brackets=results))
    assert len(rows)==9
    return dict(source=d.name,rows=rows,
                scope='Same endpoint. Original 18 arm readings and respective adjacent object samples. '
                'Nominal offline search only. No dynamics, action, payload or claim of global infeasibility.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF334'
    # Keep OMPL's native progress stream out of the JSON report.
    with os.fdopen(os.dup(1),'w') as out:
        os.dup2(2,1)
        print(json.dumps(dict(code=(job/'code').read_text().strip(),job=job.name,**review()),
                         allow_nan=False,indent=1),file=out)
