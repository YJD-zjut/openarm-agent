"""Offline only. Rigid top centre ground truth at the exact exposure."""
from pathlib import Path
import sys,json
import numpy as np
from scipy.spatial.transform import Rotation


def project(p):
    meta=json.loads(next(p.glob('?'*32+'.json')).read_bytes())
    frame=meta['frames']['d415']
    cam=np.linalg.inv(frame['T_base_optical'])
    cfg=json.loads((p/'config.json').read_bytes())
    trace=np.load(p/'physics.npz')
    i,=np.flatnonzero(trace['time']==frame['sim_time'])
    intr=frame['components']['intrinsics']
    out={}
    for n,item in enumerate(cfg['objects']):
        q=trace['qpos'][i,18+7*n:25+7*n]
        direction=Rotation.from_quat(q[[4,5,6,3]]).as_matrix()[:,2]
        xyz=q[:3]+direction*(cfg['shapes09'][n][1][-1]/2)
        x,y,z=(cam@np.r_[xyz,1])[:3]
        u=intr['ppx']+intr['fx']*x/z
        out[item[3]]=dict(top=xyz.tolist(),u=u)
    return out


if __name__=='__main__':
    root=Path(sys.argv[1])
    for tag in ('V02','V03','V04','V05'):
        p=root/'runs'/(root/(tag+'.log')).read_text().splitlines()[0].split()[-1]
        print(tag,project(p))
