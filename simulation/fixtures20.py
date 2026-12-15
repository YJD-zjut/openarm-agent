"""Privileged reset only. No imports from actor; no pose writes during control."""
from pathlib import Path
import numpy as np,json,shutil,sys,hashlib
from libero.libero.envs import OffScreenRenderEnv
p=Path(sys.argv[1]).resolve()
names=['chocolate_pudding_1','orange_juice_1','bbq_sauce_1','ketchup_1','salad_dressing_1','alphabet_soup_1','basket_1']
for i in range(4):
    d=Path('runs/cross14')/str(2021+i)
    d.mkdir(parents=True)
    for f in ['task.bddl','cameras.json']:shutil.copyfile(p/f,d/f)
    env=OffScreenRenderEnv(bddl_file_name=str((d/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset();env.set_init_state(np.load(p/'states.npy')[0])
        e=env.env
        js=[e.objects_dict[n].joints[-1] for n in names]
        def poses():return np.array([e.sim.data.get_joint_qpos(j).copy() for j in js])
        a=poses()
        for j,k in [(0,1+i//2)]+([(3,4)] if i%2 else []):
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
        info=dict(source=1901,seed=101,case='P'+str(21+i),names=names,xy=end[:,:2].tolist(),contacts=contacts,
            valid=bool(valid),drift=float(drift),sha=hashlib.sha256((d/'states.npy').read_bytes()).hexdigest())
        (d/'source.json').write_text(json.dumps(info))
        print(info['case'],valid,drift,end[0,:2],contacts[:1])
    finally:env.close()
