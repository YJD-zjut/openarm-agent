"""Evaluator-side perturbation. Replay logged controls, then external force and neutral open holds."""
from oracle13 import *
from robosuite.utils import camera_utils as cu
import sys
from natural18j import directory
def read(p):return json.loads(p.read_text())
def make(k,group,forces,out):
    src=Path('runs')/read(Path('runs')/(group+'18f')/k/'run.json')['run']
    path=directory(k)
    t=list(map(json.loads,(src/'evaluation/trace.jsonl').read_text().splitlines()))
    assert len(t)+18<=230
    env=OffScreenRenderEnv(bddl_file_name=str((path/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        e=env.env
        for force in forces:
            env.seed(101);env.reset();env.set_init_state(np.load(path/'states.npy')[0])
            cam=read(path/'cameras.json')['far'];m=e.sim.model
            idx=m.camera_name2id('agentview')
            m.cam_pos[idx]=cam['pos'];m.cam_quat[idx]=cam['quat'];m.cam_fovy[idx]=cam['fovy'];e.sim.forward()
            for r in t:obs,*_=env.step(np.asarray(r['u']))
            err=float(np.max(np.abs(np.asarray(env.get_sim_state())-t[-1]['state'])))
            assert err<1e-7,err
            basket=e.obj_body_id['basket_1'];obj=e.obj_body_id['orange_juice_1']
            start=e.sim.data.body_xpos[basket].copy()
            dest=out/(k+'_'+group+'_'+str(force));dest.mkdir()
            seq=[]
            for i in range(18):
                v=force if i<3 else 0
                e.sim.data.xfrc_applied[basket,0]=v
                u=np.r_[np.zeros(6),-1.]
                obs,*_=env.step(u)
                b,j=[e.sim.data.body_xpos[z].copy() for z in (basket,obj)]
                seq.append(dict(step=len(t)+i+1,state=env.get_sim_state().tolist(),u=u.tolist(),force_N=v,basket=b.tolist(),obj=j.tolist(),success=bool(env.check_success())))
            d={}
            for c in ['agentview','robot0_eye_in_hand']:
                d[c]=obs[c+'_image'][::-1];d[c+'_z']=cu.get_real_depth_map(env.sim,obs[c+'_depth'][::-1].squeeze())
                d[c+'_K']=cu.get_camera_intrinsic_matrix(env.sim,c,384,384)
                d[c+'_T']=cu.get_camera_extrinsic_matrix(env.sim,c)
            np.savez_compressed(dest/'after.npz',**d)
            mm=round(float(np.linalg.norm(b[:2]-start[:2])*1000),2)
            (dest/'audit.json').write_text(json.dumps(dict(run=src.name,err=err,mm=mm,trace=seq)))
            print('CASE',dest.name,err,mm,seq[-1]['success'],round(float(np.linalg.norm(j[:2]-b[:2])*1000)),flush=True)
    finally:env.close()
if __name__=='__main__':
    for k in sys.argv[2:]:
        for g in (['JA','KO'] if k!='J5' else ['JD','KO']):make(k,g,[float(x) for x in sys.argv[1].split(',')],Path('../../v18k'))
