# A2.2 reset22.py (5d5457b), trusted source rows extracted in VLM environment.
"""Privileged reset only. No imports from actor; no pose writes during control."""
from pathlib import Path
import numpy as np,json,shutil,sys,hashlib
from libero.libero.envs import OffScreenRenderEnv
from egl import check_display
from fixtures18f import cases
lib=next(Path('../../v10/benchmark/lib').glob('python*/site-packages/libero/libero'))
for i,swap in enumerate([1,3,4,5,1,2,4,5]):
    index=[7,36][i//4]
    key='PJ'[i//4]
    task=cases[key][1]
    f=lib/'init_files'/(task+'.pruned_init')
    src=np.load(Path("../../")/(key+".npy")).copy()
    d=Path('runs/cross14')/str(3400+i)
    d.mkdir(parents=True)
    shutil.copyfile(lib/'bddl_files'/(task+'.bddl'),d/'task.bddl')
    env=OffScreenRenderEnv(bddl_file_name=str((d/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset();check_display();env.set_init_state(src)
        e=env.env
        m=env.sim.model;j=m.camera_name2id('agentview')
        (d/'cameras.json').write_text(json.dumps(dict(far=dict(pos=m.cam_pos[j].tolist(),quat=m.cam_quat[j].tolist(),fovy=float(m.cam_fovy[j])))))
        target={'P':'chocolate_pudding_1','J':'orange_juice_1'}[key]
        names=[target]+[n for n in e.obj_body_id if n not in (target,'basket_1')]+['basket_1']
        assert len(names)==7,names
        js=[e.objects_dict[n].joints[-1] for n in names]
        def poses():return np.array([e.sim.data.get_joint_qpos(j).copy() for j in js])
        a=poses()
        for j,k in [(0,swap)]:
            a[[j,k],:2]=a[[k,j],:2]
            for r in (j,k):e.sim.data.set_joint_qpos(js[r],a[r])
        e.sim.forward()
        np.save(d/'states.npy',[env.get_sim_state()])
        from robosuite.utils import camera_utils as cu
        for _ in range(9):env.step(np.r_[np.zeros(6),-1.])
        original=env.sim.render
        labels={}
        def hook(*args,**kw):
            result=original(*args,**kw)
            cam=kw.get("camera_name")
            if kw.get("depth"):
                seg=original(width=384,height=384,camera_name=cam,segmentation=True)[::-1]
                masks={}
                for obj in ["chocolate_pudding_1","orange_juice_1","basket_1"]:
                    ids=[g for g in range(m.ngeom) if m.geom_bodyid[g]==e.obj_body_id[obj] or (m.body_id2name(m.geom_bodyid[g]) or '').startswith(obj+'_')]
                    masks[obj[:-2].replace('_',' ')]=np.isin(seg[...,1],ids)&(seg[...,0]==5)
                labels[cam]=masks
            return result
        env.sim.render=hook
        obs=env.step(np.r_[np.zeros(6),-1.])[0]
        env.sim.render=original
        for cam in ['agentview','robot0_eye_in_hand']:
            np.savez_compressed(d/(cam+'.npz'),rgb=obs[cam+'_image'][::-1],z=cu.get_real_depth_map(env.sim,obs[cam+'_depth'][::-1].squeeze()),K=cu.get_camera_intrinsic_matrix(env.sim,cam,384,384),T=cu.get_camera_extrinsic_matrix(env.sim,cam),time=env.sim.data.time)
            np.savez_compressed(d/(cam+'.truth.npz'),**labels[cam])
        end=poses();drift=np.linalg.norm(end[:,:2]-a[:,:2],axis=1).max()
        contacts=[]
        for c in e.sim.data.contact[:e.sim.data.ncon]:
            bodies=[e.sim.model.body_id2name(e.sim.model.geom_bodyid[g]) or '' for g in (c.geom1,c.geom2)]
            if len({n for n in names if any(b.startswith(n) for b in bodies)})>1:contacts.append(bodies)
        valid=not contacts and not env.check_success() and drift<.003
        info=dict(source=hashlib.sha256(f.read_bytes()).hexdigest(),index=index,task=task,swap=names[swap],seed=101,case=key+str(3400+i),names=names,xy=end[:,:2].tolist(),contacts=contacts,
            valid=bool(valid),drift=float(drift),sha=hashlib.sha256((d/'states.npy').read_bytes()).hexdigest())
        (d/'source.json').write_text(json.dumps(info))
        print(info['case'],valid,drift,end[0,:2],contacts[:1])
    finally:env.close()
