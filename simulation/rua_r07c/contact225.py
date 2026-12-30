"""Offline only. Contrast ideal path and actual finger poses using the SAME initial cloud."""
from pathlib import Path
import json
import numpy as np
import mujoco as mj
from scipy.spatial import cKDTree
from r03_plan import predict, Static, visible_clouds, hand


def audit(r):
    events=list(map(json.loads,next(r.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    assert events[-1]['unknown'] and events[-1]['locked']
    dispatch,=[x for x in events if x['kind']=='dispatch']
    p=dict(np.load(r/'1.npz',allow_pickle=False))
    xml=r/'actual.xml'
    ideal=predict(xml,p,p['arm_q'],dispatch['cmd'])
    assert ideal['samples']==ideal['expected']==57 and not ideal['peak']['finger']
    s=Static(xml)
    m,d=s.m,s.d
    d.qpos[:7]=p['arm_q']
    d.qpos[7:9]=p['jaw']
    s.reset(d.qpos.copy())
    tree=cKDTree(np.vstack(list(visible_clouds(s,p).values())))
    assert tree.n==ideal['visible_points']==257286
    g=m.geom('gripper0_finger1_collision').id
    pad=m.geom('gripper0_finger1_pad_collision').id
    assert (g,pad)==(68,69) and m.body(m.geom_bodyid[pad]).parentid[0]==m.geom_bodyid[g]
    n,b=hand(m)[g]
    def transform():
        R=d.site_xmat[s.site].reshape(3,3)
        return R.T@(d.geom_xpos[g]-d.geom_xpos[pad]), R.T@d.geom_xmat[g].reshape(3,3)
    def count(center,rot):
        pts=tree.data[tree.query_ball_point(center,m.geom_rbound[g])]
        return int(np.sum((((pts-center)@rot)@n.T+b<=0).all(axis=1)))
    path=[]
    for q in ideal['joints']:
        d.qpos[:7]=q
        mj.mj_fwdPosition(m,d)
        if not path:offset,relative=transform()
        a,B=transform()
        assert np.allclose(a,offset) and np.allclose(B,relative)
        assert count(d.geom_xpos[g],d.geom_xmat[g].reshape(3,3))==0
        path.append(d.site_xpos[s.site].copy())
    dense_peak=0
    joints=np.array(ideal['joints'])
    for u,v in zip(joints,joints[1:]):
        for q in np.linspace(u,v,21)[1:-1]:
            d.qpos[:7]=q
            mj.mj_fwdPosition(m,d)
            dense_peak=max(dense_peak,count(d.geom_xpos[g],d.geom_xmat[g].reshape(3,3)))
    samples=[]
    for row in map(json.loads,(r/'evaluation/a11.jsonl').read_bytes().splitlines()):
        if row['key'][0]!=dispatch['execution']: continue
        R=np.reshape(row['basis'],(3,3))
        center=row['pads'][0]+R@offset
        v=count(center,R@relative)
        touch=[p[4] for p in row['pairs'] if set(p[:2])=={68,74}]
        pos=np.array(row['tcp'])
        t=np.clip((pos-path[0])@(path[-1]-path[0])/np.sum((path[-1]-path[0])**2),0,1)
        correction=path[0]+t*(path[-1]-path[0])-pos
        samples.append(dict(projected=count(center+correction,R@relative),index=row['index'],step_time=row['time'],overlap=v,
            tcp_chord_mm=1000*float(np.linalg.norm(pos-(path[0]+t*(path[-1]-path[0])))),
            contact=touch,error=row['error']))
    return dict(dense_peak=dense_peak,projected_peak=max(x['projected'] for x in samples),ideal_finger_peak=ideal['peak']['finger'],points=tree.n,
        first_visible=next((x for x in samples if x['overlap']),None),
        first_contact=next(x for x in samples if x['contact']),
        max_overlap=max(x['overlap'] for x in samples),
        hits=sum(bool(x['contact']) for x in samples),checked=len(samples),
        last=samples[-1])


if __name__=='__main__':
    print(json.dumps(audit(Path('runs/c39c9184d7364dd49390ca1503067ad1')),indent=2))
