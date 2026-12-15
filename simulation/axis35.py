from oracle13 import *
from scipy.spatial.transform import Rotation
p=Path('runs/cross14/3501')
env=OffScreenRenderEnv(bddl_file_name=str((p/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
try:
 env.seed(101);env.reset();env.set_init_state(np.load(p/'states.npy')[0])
 for i in range(10):
    o=env.step(np.r_[np.zeros(6),-1.])[0]
    m=env.sim.model
    idx=[j for j in range(m.njnt) if 'finger_joint' in (m.joint_id2name(j) or '')]
    assert len(idx)==2
    R=Rotation.from_quat(o['robot0_eef_quat']).as_matrix()
    for j in idx:
        axis=env.sim.data.body_xmat[m.jnt_bodyid[j]].reshape(3,3)@m.jnt_axis[j]
        v=R.T@axis
        print(i,j,v)
        assert abs(v[1])>.999
    if i==9:
        for g in range(m.ngeom):
            if "pad_collision" in (m.geom_id2name(g) or ""):
                print(m.geom_id2name(g),R.T@(env.sim.data.geom_xpos[g]-o["robot0_eef_pos"]),m.geom_size[g],R.T@env.sim.data.geom_xmat[g].reshape(3,3),o["robot0_gripper_qpos"])
finally:env.close()
