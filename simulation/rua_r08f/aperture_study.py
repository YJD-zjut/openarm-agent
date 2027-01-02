"""F279. Recheck every recorded KDL/native configuration of OF278."""
from collections import Counter
import json
import numpy as np
from model import axes,pose
from plan import Rot

from .preview_probe import first_miss
from .gap_audit import records
from .aperture import offers,check_opening


def check(b,item,r):
    angle=r['yaw_deg']
    v=dict(yaw_deg=angle,source=r.get('source','original'),old=r['stage'])
    p=b.planner
    center=np.asarray(item['top'])-axes[:,2]*.010
    rot=axes@Rot.from_euler('ZX',[item['yaw']+np.deg2rad(angle),np.pi]).as_matrix()
    q=p.ik(pose(center,rot),np.asarray(r['seed']))
    if q is None:return dict(v,recheck='contact_ik')
    u=p.ik(pose(center+axes[:,2]*.081,rot),q)
    if u is None:return dict(v,recheck='approach_ik')
    h=b.clearance(item,center,rot)
    high=u if h==.081 else p.ik(pose(center+h*axes[:,2],rot),u)
    if high is None:return dict(v,recheck='inspection_ik')
    start=b.d.qpos[9:16].copy()
    obstruction=p.check(b.d,[start,u,high,q,u])
    if not obstruction:return dict(v,recheck='clear')
    v.update(recheck='collision',first=obstruction[0])
    if p.check(b.d,[start,u,high]):
        return dict(v,approach_blocked=True)
    trials=[]
    for opt in offers(item,angle):
        tried=check_opening(b.m,b.d,p,high,q,u,opt['slide_m'])
        trials.append(dict(opt,**tried))
    return dict(v,approach_blocked=False,options=trials)


def main(tag='278'):
    assert __debug__
    b,item,bank,summary=first_miss(tag)
    _,_,get=records(tag)
    sid=summary['source']
    cam=json.loads(get(sid+'.surfaces.json'))
    allrows=[c for c in json.loads(get('candidates.json')) if c['snapshot_id']==sid]
    ops=[x for x in map(json.loads,get('runtime.jsonl').splitlines()) if
         x['event']=='program_component' and x['tool']=='prepare_grasp_preview'
         and x['args']['snapshot_id']==sid]
    assert [x['args']['view'] for x in ops]==['d415','d435']
    q=b.d.qpos.copy()
    views=[]
    for group,x in zip((bank,allrows[len(bank):]),ops,strict=True):
        a=x['args']
        assert group and np.array_equal(q[9:16],group[0]['seed']) and not a.get('fit_wrist')
        item=cam[a['view']][a['index']]
        b.focus=item
        results=[check(b,item,r) for r in group]
        same=sum(r['old']==r['recheck'] for r in results)
        hits=[t for r in results for t in r.get('options',[]) if t['stage']=='clear']
        views.append(dict(view=a['view'],index=a['index'],turn=x['turn'],attempts=len(group),
                     same_stage=same,results=Counter(r['recheck'] for r in results),
                     extra_paths=len(hits),clear_fractions=Counter(str(t['fraction']) for t in hits),
                     constraints=[v for v in results if 'first' in v]))
        assert np.array_equal(q,b.d.qpos)
    return dict(source=summary,views=views,
        scope='Frozen full openings and supplementary empty-hand geometry. No closure, carrying, dynamics, or success inferred.')


if __name__=='__main__':print(json.dumps(main(),allow_nan=False,indent=1))
