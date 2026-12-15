import sys,json,time
from pathlib import Path
R=Path('runs')
def gen(i):
 from capture14 import scene
 scene(R/'cross14'/str(i),i,0,offset=8)
def trial(i,mm,mode):
 from bridge11 import Arm,np,R as Rot,preflight
 start=time.monotonic()
 a=Arm(dict(initial=0,fixture14=i))
 rec=dict(i=i,mm=mm,run=a.run.name)
 try:
  a.observe()
  item=a.measure('agentview','can',[323,430,427,570],a.snap)
  c=np.r_[item['center_xy_m'],float(a.data['surface'])+(.028 if mode=="std" else .016)]
  rec['center']=c.tolist()
  q=Rot.from_euler('ZX',[0,np.pi]).as_quat()
  x=c+[-.085,0,0];up=np.array([0.,0.,.10])
  y=c+[mm*.001,0,0]
  path=[x+up,x]+([x+(y-x)*j/10 for j in range(1,10)] if mode.startswith("k") else [])+[y,x,x+up]
  preflight(a.data['eef'],path,float(a.data['base_z']),float(a.data['surface']))
  a.grip(1)
  if mode.startswith("k"):
   k=int(mode[1:])
   for v in path[:2]:a.go(v,q)
   if k:
    a.frame(dict(xyz=list(y),quat=list(q),prefix=k))
    if a.data["error"]:raise ValueError(str(a.data["error"]))
   rec["switch"]=int(a.data["steps"])
   rec["remaining"]=0
   for v in path[2:-3]:
    if v[0]>a.data["eef"][0]:
     a.go(v,q)
     rec["remaining"]+=1
   path=path[-3:]
  for v in path:a.go(v,q)
  a.observe()
  rec['status']='done'
 except ValueError as err:rec['status']=str(err)
 finally:
  rec['end']=a.state()
  a.close()
  rec['sec']=time.monotonic()-start
 return rec
def run(i,mu,mm,mode="std"):
 mat=R/'cross14'/str(i)/'condition26.txt'
 with mat.open('x') as f:f.write(str(mu))
 try:
  r=trial(i,mm,mode)
  print(r,flush=True)
  with (R/f'{i}_{mu}_{mm}_{mode}.json').open('x') as f:json.dump(r,f)
 finally:mat.unlink()
if __name__=='__main__':
 op,i,*args=sys.argv[1:]
 if op=='gen':gen(int(i))
 else:run(int(i),float(args[0]),int(args[1]),*args[2:])
