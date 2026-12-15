from fixtures18f import cases,directory
from pathlib import Path
import json,shutil
for fam,source in enumerate([3302,3502]):
 for flip in range(2):
  for j,target in enumerate(['ketchup','bbq_sauce']):
    name='KB'[j]+str(41+2*fam+flip)
    cases[name]=(4100+fam*4+flip*2+j,'libero_object/pick_up_the_'+target+'_and_place_it_in_the_basket',0)

if __name__=='__main__':
 from oracle13 import OffScreenRenderEnv,np
 for fam,source in enumerate([3302,3502]):
    src=Path('runs/cross14')/str(source)
    env=OffScreenRenderEnv(bddl_file_name=str((src/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
    try:
        env.seed(101);env.reset()
        v=np.load(src/'states.npy')[0]
        env.set_init_state(v.copy())
        m=env.sim.model
        ids=[env.env.obj_body_id[n] for n in ['ketchup_1','bbq_sauce_1']]
        idx=[1+m.jnt_qposadr[m.body_jntadr[j]] for j in ids]
        for j,i in zip(ids,idx):assert np.allclose(v[i:i+3],env.sim.data.body_xpos[j])
        for flip in range(2):
            x=v.copy()
            if flip:
                a,b=idx
                x[a:a+2],x[b:b+2]=v[b:b+2],v[a:a+2]
            env.reset();env.set_init_state(x.copy())
            before=env.sim.data.body_xpos[ids].copy()
            history=[]
            for _ in range(10):
                env.step(np.r_[np.zeros(6),-1.])
                history.append(env.sim.data.body_xpos[ids].copy())
            print("xyz shift",history[-1]-before,"last5",np.ptp(history[-5:],axis=0).max(),flush=True)
            drift=float(np.linalg.norm(env.sim.data.body_xpos[ids]-before,axis=1).max())
            print(source,flip,drift,flush=True)
            body=set(ids)
            contacts=[(int(m.geom_bodyid[c.geom1]),int(m.geom_bodyid[c.geom2]),float(c.dist)) for c in env.sim.data.contact[:env.sim.data.ncon] if body.intersection([m.geom_bodyid[c.geom1],m.geom_bodyid[c.geom2]])]
            print(contacts,flush=True)
            assert np.linalg.norm((history[-1]-before)[:,:2],axis=1).max()<.002
            assert np.ptp(history[-5:],axis=0).max()<.002 and not env.check_success()
            assert all(a not in body or b not in body for a,b,_ in contacts)
            assert all(v>-.002 for a,b,v in contacts)
            for p,target in zip('KB',['ketchup','bbq_sauce']):
                k=p+str(41+2*fam+flip)
                d=directory(k);d.mkdir()
                shutil.copyfile(src/'cameras.json',d/'cameras.json')
                task=(src/'task.bddl').read_text()
                old='(In ketchup_1 basket_1_contain_region)'
                assert task.count(old)==1
                (d/'task.bddl').write_text(task.replace(old,old.replace('ketchup',target)))
                np.save(d/'states.npy',[x])
                (d/'source.json').write_text(json.dumps(dict(parent=source,swap=flip,goal=target,drift=drift)))
    finally:env.close()
