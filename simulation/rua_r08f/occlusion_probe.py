"""F245. No scene stepping. Only previously recorded depth, image and calibration."""
from io import BytesIO
import json
import os
import numpy as np
from PIL import Image
from general09 import patches
from model import axes
from plan import Rot
from .gap_audit import records
from .occlusion import complete
from .target_track import PatchTrack
from .preview_probe import first_miss,evaluate,Chain,library,pose
from .entry import rotations


def recorded(get,sid):
    header=json.loads(get(sid+'.json'))
    z=np.load(BytesIO(get(sid+'d415.npy')),allow_pickle=False)
    rgb=np.asarray(Image.open(BytesIO(get(sid+'d415.png'))))
    T=np.array(header['frames']['d415']['T_base_optical'])
    members=[]
    frame=(rgb,z,T)
    items=patches(frame,'d415',members=members)
    assert items==json.loads(get(sid+'.surfaces.json'))['d415']
    return frame,items,members


def search(b,item):
    c=Chain(b.m)
    b.cfg['predict09']=True
    q0=b.d.qpos[9:16].copy()
    center=np.array(item['top'])-axes[:,2]*.010
    options=[]
    for yaw in [*b.orientations(item),*rotations(item)]:
        R=axes@Rot.from_euler('ZX',[item['yaw']+np.deg2rad(yaw),np.pi]).as_matrix()
        for offer in c.solutions(pose(center,R),q0):
            res,u=evaluate(b,item,yaw,np.array(offer['q']))
            if res['stage']=='clear':
                h=b.clearance(item,center,R)
                px=b.projection(item,pose(center+axes[:,2]*h,R))
                options.append(dict(yaw=yaw,seed=offer['seed'],rise=h,
                    margin_px=float(min(px.min(),([640,480]-px).min()))))
                break
    return options


def run():
    h,_,get=records('219')
    ops=json.loads(get('operations.json'))
    assert h['termination']=='stop' and ops[0]['reason']=='visual_target_changed'
    anchor=ops[0]['observation_before']
    new=ops[1]['observation_before']
    target=ops[0]['intent']['preview_id']
    events=json.loads(get('events.json'))['calls']
    cid,=[c['id'] for r in events for c in r['result'].get('components',[])
          if c['tool']=='prepare_grasp_preview' and
          any(x['preview_id']==target for x in c['result'].get('options',[]))]
    args,=[r['args'] for r in map(json.loads,get('runtime.jsonl').splitlines())
              if r['event']=='program_component' and r['cid']==cid]
    assert args['view']=='d415' and args['snapshot_id']==anchor
    frame,first,members=recorded(get,anchor)
    j=args['index']
    prior=first[j]
    patch=PatchTrack(frame,anchor,j,prior,members[j])
    std=patch.anchor.color_std
    rgbd,current,_=recorded(get,new)
    b,observed,_,summary=first_miss('219')
    assert b.snap==new and observed==current[summary['index']]
    i=summary['index']
    proposed,detail=complete(prior,std,rgbd,current,i)
    rgb,z,T=rgbd
    controls=dict(full=complete(prior,std,frame,first,j)[0],
          duplicate=complete(prior,std,rgbd,[*current,dict(observed)],i)[0],
          appearance=complete(dict(prior,rgb=[255.]*3),std,rgbd,current,i)[0])
    for name,d in [('farther',z+.1),('nearer',z*.5),('missing',z*0)]:
        controls[name]=complete(prior,std,(rgb,d,T),current,i)[0]
    alt,_,get2=records('215')
    ops2=json.loads(get2('operations.json'))
    assert not alt['controller_isolated'] and ops2[0]['reason']=='visual_target_changed'
    sid=ops2[2]['observation_before']
    _,items,_=recorded(get2,sid)
    later=items[0]['top']
    err=lambda x:float(np.linalg.norm(np.subtract(x['top'],later))*1000)
    return dict(anchor=anchor,selected=j,prior=prior,first_miss=summary,observed=observed,
            std=std.tolist(),regions=detail,proposed=proposed,controls=controls,
            other_trial=dict(tag='215',sid=sid,index=0,top=later,
              interpretation='Separate capture under same perturbation. Not ground truth or an input.'),
            measured_diff_mm=err(observed),hypothesis_diff_mm=err(proposed) if proposed else None,
            observed_options=search(b,observed),proposed_options=search(b,proposed) if proposed else [])


if __name__=='__main__':
    assert __debug__
    fd=os.dup(1)
    os.dup2(2,1)
    library()
    result=run()
    with os.fdopen(fd,'w') as out:
        print(json.dumps(result,indent=1,allow_nan=False),file=out)
