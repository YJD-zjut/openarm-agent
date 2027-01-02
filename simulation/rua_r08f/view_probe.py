"""F248. Same calibrated partial view and search seeds. No camera rendering or step."""
from io import BytesIO
import json
import numpy as np
from general09 import Monitor
from model import axes,pose
from plan import Rot
from .gap_audit import records
from .occlusion_probe import recorded
from .target_track import PatchTrack
from .occlusion import hypotheses
from .seed_probe import body
from .field import survey


def run(*,lateral=False):
    h,_,get=records('246')
    assert h['termination']=='stop' and not h['controller_isolated'] and not h['exception']
    ops=json.loads(get('operations.json'))
    op=ops[1]
    assert op['reason']=='wrist_visibility' and ops[0]['reason']=='visual_target_changed'
    r=op['wrist_review']
    i=r['selected']
    j=r['index']
    frame,first,members=recorded(get,r['source'])
    patch=PatchTrack(frame,r['source'],j,first[j],members[j])
    sid=r['partial']
    fresh,observed,_=recorded(get,sid)
    proposals,regions=hypotheses(first[j],patch.anchor.color_std,fresh,observed,i)
    assert proposals==r['options'] and regions==r['regions']
    info=json.loads(get(sid+'.json'))
    t=info['sim_time']
    with np.load(BytesIO(get('physics.npz'))) as f:
        k=np.flatnonzero(f['time']<=t+1e-8)[-1]
        qpos=f['qpos'][k].copy()
        lag=t-f['time'][k]
        assert -1e-8<=lag<=.010001
    qpos[:18]=info['joint_state']['position']
    b=body(json.loads(get('config.json')),sid,qpos)
    b.cfg['predict09']=True
    b.monitor=Monitor()
    b.log09=lambda row:None
    b.frames={'d435':(None,None,np.array(info['frames']['d435']['T_base_optical']))}
    options=[v for row in json.loads(get('events.json'))['calls'] for z in row['result'].get('components',[])
             if z['tool']=='prepare_grasp_preview' and z['result'].get('wrist_review')
             for v in z['result']['options']]
    current=observed[i]
    center=np.asarray(current['top'])-axes[:,2]*.010
    out=[]
    seeds=[x for x in json.loads(get('candidates.json')) if x['snapshot_id']==sid and not x['rejected']]
    for row,opt in zip(seeds,options,strict=True):
        yaw=opt['yaw_deg']
        assert yaw==row['yaw_deg']
        R=axes@Rot.from_euler('ZX',[current['yaw']+np.deg2rad(yaw),np.pi]).as_matrix()
        q=b.planner.ik(pose(center,R),np.array(row['seed']))
        u=b.planner.ik(pose(center+axes[:,2]*.081,R),q)
        old=b.clearance(current,center,R)
        winner,checks=survey(b,[current,*proposals],center,R,u,q,all_heights=True)
        v,=[v for v in checks if v['rise']==old]
        assert abs(v['px'][0]-opt['projected_border_px'])<.1
        if lateral:
            from .field import fit
            assert not b.planner.check(b.d,[b.d.qpos[9:16].copy(),u])
            winner,checks=fit(b,[current,*proposals],center,R,u,q,all_heights=True)
        picked=opt['preview_id']==op['intent']['preview_id']
        out.append(dict(yaw=yaw,selected=picked,old=old,displayed=opt['projected_border_px'],
              old_minimum=min(v['px']),checks=checks,chosen=winner[0]['rise'] if winner else None))
    assert sum(r['selected'] for r in out)==1
    return dict(source=sid,world_lag_ms=lag*1000,candidates=out)


if __name__=='__main__':
    assert __debug__
    import sys
    assert sys.argv[1:] in ([],['--lateral'])
    print(json.dumps(run(lateral=bool(sys.argv[1:])),indent=1,allow_nan=False))
