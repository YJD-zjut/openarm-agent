"""Frozen historical views only. No motion. Segment IDs for scoring only."""
from pathlib import Path
import hashlib,json,mujoco
from PIL import Image
from scipy.ndimage import binary_erosion
from libero.libero.envs import OffScreenRenderEnv
from robosuite.utils import camera_utils as cu
import numpy as np
from r01_connect import measure

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def audit(p):
    d=json.loads(p.read_text())
    run=Path('runs')/d['run']
    src=Path('runs/cross14')/str(d['key'])
    img=run/'1.npz'
    maskfile=run/(d['obj']['id']+'.png')
    trace=run/'evaluation/trace.jsonl'
    paths=[p,img,maskfile,trace,src/'task.bddl',src/'cameras.json']
    mask=np.array(Image.open(maskfile))>0
    with np.load(img) as a:
        rgb=a['agentview'];z=a['agentview_z']
        l,t,r,b=np.rint(np.array(d['box'])*384/1000).astype(int)
        wide=np.clip([l-(r-l),t-(b-t),r+(r-l),b],0,384)*1000/384
        plans={name:measure(a,seed,box,True) for name,seed,box in [
            ('original',mask,d['box']),('wide',mask,wide),
            ('wide_core',binary_erosion(mask,iterations=1),wide)]}
        plans["restricted"]=measure(a,mask,wide,True,top_only=True)
    env=OffScreenRenderEnv(bddl_file_name=str(paths[4].resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset();s=env.sim;m=s.model
        cam=json.loads(paths[5].read_text())['far'];j=m.camera_name2id('agentview')
        m.cam_pos[j]=cam['pos'];m.cam_quat[j]=cam['quat'];m.cam_fovy[j]=cam['fovy']
        row=json.loads(trace.read_text().splitlines()[9])
        assert row['step']==10
        s.set_state_from_flattened(np.array(row['state']));s.forward()
        color,dep=s.render(384,384,camera_name='agentview',depth=True)
        seg=s.render(384,384,camera_name='agentview',segmentation=True)[::-1]
        valid=seg[:,:,0]==int(mujoco.mjtObj.mjOBJ_GEOM)
        body=np.full(z.shape,-1)
        body[valid]=m.geom_bodyid[seg[:,:,1][valid]]
        target=m.body_name2id(d['target']+'_1_main')
        movable=np.array([i for i in range(m.nbody) if m.body_jntnum[i] and m.jnt_type[m.body_jntadr[i]]==0 and i!=target])
        aligned=(color[::-1]==rgb).all(axis=2)&(np.abs(cu.get_real_depth_map(s,dep[::-1])-z)<.0001)
        out=dict(key=p.stem,hashes={str(f):digest(f) for f in paths},plans={})
        for name,(roi,seed,top,cost,h) in plans.items():
            obj=body[roi]==target
            neighbor=np.isin(body[roi],movable)
            def count(x):
                return [int((x&m).sum()) for m in (obj,neighbor,~(obj|neighbor),~aligned[roi])]
            def high(x):
                return round(float(np.percentile(h[x],98)),3) if x.any() else None
            result=dict(seed=count(seed),top=count(top),box98=high(top|seed),sweep={})
            for g in (3,6,12,24):
                add=top&(cost<=g)
                region=seed|add
                cutoff=np.percentile(h[region],98)
                result['sweep'][g]=dict(add=count(add),upper=count(region&(h>=cutoff)),height=high(region))
            out['plans'][name]=result
        print(json.dumps(out),flush=True)
    finally:env.close()

for p in sorted(Path('../../R01/lift08/release').glob('????-?.json')):audit(p)
