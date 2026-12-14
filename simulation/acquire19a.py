"""Disjoint acquisition and sealed evaluation; do not run sealed cases."""
from fixtures18f import cases
import sys
for i,(key,index) in enumerate([('P7',8),('J7',33),('P8',44),('J8',7)]):
 cases[key]=(1901+i,cases[key[0]][1],index)
acquire=('P7','J7','P8','J8')
if __name__=='__main__':
 if sys.argv[1]=='prepare':
  from oracle13 import *
  from suite12 import BASE,digest
  import torch,shutil
  from fixtures18f import directory
  lib=next((BASE/'v10/benchmark/lib').glob('python*/site-packages/libero/libero'))
  for key in acquire:
   num,name,i=cases[key]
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
 else:
  from collect18m import task,run
  for key in sys.argv[1:]:
   assert key in acquire
   run(key,experiment=task('QA',key))
