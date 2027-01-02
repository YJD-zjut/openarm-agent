"""Reconstruct offered yaws from public options, known intrinsics and D415."""
from pathlib import Path
import json,os
from time import monotonic
import numpy as np
from plan import Planner,Rot
from model import axes,pose
from .finger_sweep import default_body,predict
from .cropped_pair import known_components,frame,records


def study(tag,ordinal):
    h,p,get=records(tag)
    ops=json.loads(get('operations.json'))
    seq=known_components(get,json.loads(get('events.json')),ops)
    op=ops[ordinal-1]
    key=op['intent']['preview_id']
    i,args,options=next((i,a,u['options']) for i,t,a,u in seq
        if t=='prepare_grasp_preview' and any(w['preview_id']==key for w in u.get('options',[])))
    sid=args['snapshot_id']
    assert sid==op['observation_before'] and args['view']=='d415'
    visible,T=frame(get,sid,'d415')
    index=args['index']
    item=visible[index]
    seeds=[v for v in json.loads(get('candidates.json')) if v['snapshot_id']==sid and not v['rejected']]
    p=Planner(default_body())
    center=np.array(item['top'])-axes[:,2]*.010
    qs=[]
    for x in options:
        yaw=x['yaw_deg']
        v=next(z for z in seeds if z['yaw_deg']==yaw)
        R=axes@Rot.from_euler('ZX',[item['yaw']+np.deg2rad(yaw),np.pi]).as_matrix()
        q=p.ik(pose(center,R),np.array(v['seed']))
        assert q is not None
        qs.append(q)
    tic=monotonic()
    raw=predict(qs,visible,index,T)
    px=predict(qs,visible,index,T,True)
    return dict(source=tag,operation=ordinal,turn=i,snapshot=sid,patches=visible,index=index,
        projection_time_s=monotonic()-tic,choices=[
          dict(key=x['preview_id'],yaw_deg=x['yaw_deg'],used=x['preview_id']==key,raw=a,border=b)
          for x,a,b in zip(options,raw,px,strict=True)])


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),
        scope='D415 nominal intent before wrist update. Static rigid tops and symmetric slide only. '
              'One pixel on each edge is a sensitivity test. Not a safety check or execution.',
        cases=[study(*args) for args in [('336',5),('338',3),('332',2),('332',5)]]),indent=1,allow_nan=False))
