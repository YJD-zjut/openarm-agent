import sys
from pathlib import Path
import json
cases={
 'P':(1810,'libero_object/pick_up_the_chocolate_pudding_and_place_it_in_the_basket',12),
 'J':(1811,'libero_object/pick_up_the_orange_juice_and_place_it_in_the_basket',23),
 'C':(1812,'libero_goal/put_the_cream_cheese_in_the_bowl',34)}
original=tuple(cases)
cases.update({k+"2":(n+3,t,i+1) for k,(n,t,i) in list(cases.items())})
def directory(k):return Path('runs/cross14')/str(cases[k][0])
if __name__=='__main__':
    from natural18j import cases,directory,new
    from oracle13 import *
    from suite12 import BASE,digest
    import torch,shutil
    lib=next((BASE/'v10/benchmark/lib').glob('python*/site-packages/libero/libero'))
    for key,(num,name,i) in cases.items():
        if len(sys.argv)>1 and key not in sys.argv[1:]:continue
        d=directory(key);d.mkdir()
        file=lib/'init_files'/(name+'.pruned_init')
        src=np.asarray(torch.load(file,weights_only=False))[i]
        task=lib/'bddl_files'/(name+'.bddl')
        shutil.copyfile(task,d/'task.bddl')
        env=OffScreenRenderEnv(bddl_file_name=str(task),camera_heights=384,camera_widths=384,camera_depths=True)
        try:
            env.seed(101);env.reset();env.set_init_state(src.copy())
            np.save(d/'states.npy',[src])
            m=env.sim.model;j=m.camera_name2id('agentview')
            (d/'cameras.json').write_text(json.dumps(dict(far=dict(pos=m.cam_pos[j].tolist(),quat=m.cam_quat[j].tolist(),fovy=float(m.cam_fovy[j])))))
            for _ in range(10):env.step(np.r_[np.zeros(6),-1.])
            assert not env.check_success()
            (d/'source.json').write_text(json.dumps(dict(task=name,index=i,source=digest(file),bddl=digest(task))))
        finally:env.close()
