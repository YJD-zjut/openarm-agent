"""Setup only: counterbalanced initial XY assignments before simulation."""
from oracle13 import *
import shutil,hashlib
from suite12 import V
task=Path(get_libero_path('bddl_files'))/(TASKS['D']+'.bddl')
env=OffScreenRenderEnv(bddl_file_name=str(task),camera_heights=384,camera_widths=384,camera_depths=True)
try:
    env.seed(101);env.reset()
    src=np.load(V/'D.npy')[7]
    names=['butter_1','chocolate_pudding_1','tomato_sauce_1']
    for idx in range(3):
        env.set_init_state(src.copy())
        joints=[env.env.objects_dict[n].joints[-1] for n in names]
        poses=[env.sim.data.get_joint_qpos(j).copy() for j in joints]
        xy=[z[:2].copy() for z in poses]
        for n,(j,z) in enumerate(zip(joints,poses)):
            z[:2]=xy[(n+idx)%3]
            env.sim.data.set_joint_qpos(j,z)
        env.sim.forward()
        d=Path('runs/cross14')/str(1800+idx);d.mkdir()
        shutil.copyfile(task,d/'task.bddl')
        np.save(d/'states.npy',[env.get_sim_state()])
        cam=env.sim.model.camera_name2id('agentview')
        (d/'cameras.json').write_text(json.dumps(dict(far=dict(pos=env.sim.model.cam_pos[cam].tolist(),quat=env.sim.model.cam_quat[cam].tolist(),fovy=float(env.sim.model.cam_fovy[cam])))))
        for _ in range(10):env.step(np.r_[np.zeros(6),-1.])
        end=[env.sim.data.get_joint_qpos(j).copy() for j in joints]
        print(idx,np.round(np.array(end)[:,:3],4),env.check_success(),hashlib.sha256((d/'states.npy').read_bytes()).hexdigest())
        assert not env.check_success() and max(np.linalg.norm(x[:2]-y[:2]) for x,y in zip(poses,end))<.003
finally:env.close()
