import sys
from fixtures18f import cases,directory
for key,num,item,index in [('U3',3501,'butter',27),('K3',3502,'ketchup',6)]:
    cases[key]=num,f'libero_object/pick_up_the_{item}_and_place_it_in_the_basket',index
if __name__=='__main__':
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
