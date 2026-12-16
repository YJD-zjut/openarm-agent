"""Offline privileged audit. No simulator stepping or action generation."""
from pathlib import Path
import numpy as np,json,mujoco
from PIL import Image
from libero.libero.envs import OffScreenRenderEnv
from robosuite.utils import camera_utils as cu
d=json.loads(Path('../../R01/lift08/release/3501-0.json').read_text())
p=Path('runs')/d['run'];src=Path('runs/cross14/3501')
env=OffScreenRenderEnv(bddl_file_name=str((src/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
try:
    env.seed(101);env.reset();s=env.sim;m=s.model
    cam=json.loads((src/'cameras.json').read_text())['far'];j=m.camera_name2id('agentview')
    m.cam_pos[j]=cam['pos'];m.cam_quat[j]=cam['quat'];m.cam_fovy[j]=cam['fovy']
    palm=m.geom_name2id('gripper0_hand_collision')
    bottle=m.body_name2id('ketchup_1_main')
    ids=np.flatnonzero(m.geom_bodyid==bottle)
    geom=[int(g) for g in ids if m.geom_contype[g] or m.geom_conaffinity[g]]
    goal=np.array(d['preview']['options'][0]['contact_m'])
    for line in (p/'evaluation/trace.jsonl').read_text().splitlines():
        t=json.loads(line);i=t['step']
        if i!=10 and i<50:continue
        s.set_state_from_flattened(np.array(t['state']));s.forward()
        if i==10:
            a=np.load(p/'1.npz')
            rgb,depth=s.render(384,384,camera_name='agentview',depth=True)
            seg=s.render(384,384,camera_name='agentview',segmentation=True)[::-1]
            z=a['agentview_z'];k=a['agentview_K'];M=a['agentview_T']
            err=np.abs(cu.get_real_depth_map(s,depth[::-1])-z)*1000
            mask=np.array(Image.open(p/(d['obj']['id']+'.png')))>0
            y,x=np.indices(mask.shape)
            l,t0,h,b=np.rint(np.array(d['box'])*384/1000).astype(int)
            top=(x>=l)&(x<h)&(y>=t0)&(y<np.where(mask)[0].min())&np.isfinite(z)
            height=1000*(M[2,3]+z*(M[2,0]*(x-k[0,2])/k[0,0]+M[2,1]*(y-k[1,2])/k[1,1]+M[2,2]))
            target=(seg[:,:,0]==int(mujoco.mjtObj.mjOBJ_GEOM))&np.isin(seg[:,:,1],ids)
            high=top&(height>1000*d['obj']['high_m'])
            print(json.dumps(dict(top=int(top.sum()),high_rgb_exact=int((high&target&np.all(rgb[::-1]==a["agentview"],axis=2)).sum()),target_upper_p90=float(np.percentile(height[top&target],90)),target=int((target&top).sum()),high=int(high.sum()),high_target=int((high&target).sum()),high_matching=int((high&target&(err<.1)).sum()),depth_max_mm=float(err.max()),rgb_mismatch=int(np.any(rgb[::-1]!=a['agentview'],axis=2).sum()),mask=int(mask.sum()),in_target=int((mask&target).sum()),geom=geom)))
        else:
            pairs=[(mujoco.mj_geomDistance(m._model,s.data._data,palm,g,.2,None),g) for g in geom]
            dist,g=min(pairs)
            contacts=[float(c.dist*1000) for c in s.data.contact[:s.data.ncon] if palm in (c.geom1,c.geom2) and (c.geom1 in geom or c.geom2 in geom)]
            delta=s.data.get_site_xpos('gripper0_grip_site')-goal
            print(json.dumps(dict(step=i,nearest=g,contact_mm=contacts,raw_distance_mm=dist*1000,err_mm=(delta*1000).tolist())))
finally:env.close()
