"""Privileged reset only. No imports from actor; no pose writes during control."""
from pathlib import Path
import numpy as np,json,shutil,sys,hashlib
from libero.libero.envs import OffScreenRenderEnv
sys.path.append(str(Path("../../v10/torchlib").resolve()))
import torch
from fixtures18f import cases
lib=next(Path('../../v10/benchmark/lib').glob('python*/site-packages/libero/libero'))
for i,index in enumerate([2,6,15,27,37,46]):
    key='PJ'[i%2]
    task=cases[key][1]
    f=lib/'init_files'/(task+'.pruned_init')
    src=np.asarray(torch.load(f,weights_only=False))[index].copy()
    d=Path('runs/cross14')/str(2031+i)
    d.mkdir(parents=True)
    shutil.copyfile(lib/'bddl_files'/(task+'.bddl'),d/'task.bddl')
    env=OffScreenRenderEnv(bddl_file_name=str((d/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset();env.set_init_state(src)
        e=env.env
        m=env.sim.model;j=m.camera_name2id('agentview')
        (d/'cameras.json').write_text(json.dumps(dict(far=dict(pos=m.cam_pos[j].tolist(),quat=m.cam_quat[j].tolist(),fovy=float(m.cam_fovy[j])))))
        target={'P':'chocolate_pudding_1','J':'orange_juice_1'}[key]
        names=[target]+[n for n in e.obj_body_id if n not in (target,'basket_1')]+['basket_1']
        assert len(names)==7,names
        js=[e.objects_dict[n].joints[-1] for n in names]
        def poses():return np.array([e.sim.data.get_joint_qpos(j).copy() for j in js])
        a=poses()
        for j,k in [(0,1+i%5)]:
            a[[j,k],:2]=a[[k,j],:2]
            for r in (j,k):e.sim.data.set_joint_qpos(js[r],a[r])
        e.sim.forward()
        np.save(d/'states.npy',[env.get_sim_state()])
        for _ in range(10):env.step(np.r_[np.zeros(6),-1.])
        end=poses();drift=np.linalg.norm(end[:,:2]-a[:,:2],axis=1).max()
        contacts=[]
        for c in e.sim.data.contact[:e.sim.data.ncon]:
            bodies=[e.sim.model.body_id2name(e.sim.model.geom_bodyid[g]) or '' for g in (c.geom1,c.geom2)]
            if len({n for n in names if any(b.startswith(n) for b in bodies)})>1:contacts.append(bodies)
        valid=not contacts and not env.check_success() and drift<.003
        info=dict(source=hashlib.sha256(f.read_bytes()).hexdigest(),index=index,task=task,swap=names[1+i%5],seed=101,case=key+str(31+i),names=names,xy=end[:,:2].tolist(),contacts=contacts,
            valid=bool(valid),drift=float(drift),sha=hashlib.sha256((d/'states.npy').read_bytes()).hexdigest())
        (d/'source.json').write_text(json.dumps(info))
        print(info['case'],valid,drift,end[0,:2],contacts[:1])
    finally:env.close()
