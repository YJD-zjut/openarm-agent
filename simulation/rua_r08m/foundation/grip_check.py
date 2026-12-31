"""Post hoc, sensor-only 3-D measurements against two earlier, fixed experiences."""
from pathlib import Path
import sys
import json
import os
from time import perf_counter
import numpy as np
from PIL import Image
from backend import put
from .grip import observed_gap, summarize, prism, SCOPE


def read(p):
    return json.loads(p.read_bytes())


def frame(p,sid,cam):
    snap=read(p/f'{sid}.json')
    x=snap['frames'][cam]
    assert x['revision']==sid+cam and snap['sim_time']==x['sim_time']
    obj=x['components']
    raw=np.array(Image.open(p/obj['image']).convert('RGB'))
    z=np.load(p/obj['depth_m'],allow_pickle=False)
    cal=obj['intrinsics']
    k=np.array([[cal['fx'],0,cal['ppx']-.5],[0,cal['fy'],cal['ppy']-.5],[0,0,1.]])
    t=perf_counter()
    gap=observed_gap(z,k,x['T_base_optical'],snap['tcp_pose']['T_base_tcp'],snap['slide_m'],raw)
    return gap,perf_counter()-t


def compare(p):
    frames=[]
    for f in p.glob('*.body.json'):
        sid=f.name.split('.')[0]
        snap=read(p/f'{sid}.json')
        row=dict(id=sid,operation=snap['operation_number'],sim_s=snap['sim_time'])
        for cam in ['d415','d435']:
            row[cam],row[cam+'_s']=frame(p,sid,cam)
        frames.append(row)
    stages=[]
    with np.load(p/'physics.npz',allow_pickle=False) as fd:
        seq=np.c_[fd['time'],fd['qpos'][:,16]]
        for op in read(p/'stages.json'):
            if 'finished_time' not in op:
                continue
            a,b=op['initial_time'],op['finished_time']
            m=(seq[:,0]>=a)&(seq[:,0]<=b)
            if m.any():
                stages.append(dict(stage=op['label'],signal=summarize(seq[m])))
    frames.sort(key=lambda r:r['sim_s'])
    print(p.name,[(x['operation'],x['d435']['visible_inside'],x['d435'].get('median_rgb'))for x in frames])
    return dict(run=p.name,frames=frames,stages=stages)


if __name__=='__main__':
    out=Path(os.environ['R04_OUTPUT'])
    result=dict(scope=SCOPE,close_m=np.array(prism(.012)).tolist(),open_m=np.array(prism(.044)).tolist(),
                runs=[compare(Path(src)) for src in sys.argv[1:]])
    print('limits',result['close_m'])
    put(out/'measurement.json',result)
