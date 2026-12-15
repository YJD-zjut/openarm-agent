import liveha,sys,numpy as np
from harness01.preview35 import project,binding
from harness01.delegate import view
from types import SimpleNamespace
s=SimpleNamespace(data=dict(np.load(sys.argv[1])),snap='a',ops=0,plans={'p':[np.zeros(3),np.array([0.,0.,0.,1.]),np.ones(3)]})
for cam in ['agentview','robot0_eye_in_hand']:
 v=view(s,cam)
 y,x=np.where(v.valid)
 err=abs(project(s.data,cam,v.xyz[y,x])-np.c_[x,y]).max()
 print(cam,len(x),err)
 assert len(x)>0 and err<.01
 h=binding(s,cam,'p')
 for a in [s.data['eef'],s.data[cam+'_T'],s.data['jaw'],*s.plans['p']]:
  orig=a.copy()
  a.flat[0]+=.01
  assert h!=binding(s,cam,'p')
  a[:]=orig
 assert h==binding(s,cam,'p')
 s.ops+=1
 assert h!=binding(s,cam,'p')
