"""Independent local OpenArm physical/sensor baseline; never imports hardware APIs."""
import argparse,hashlib,json,uuid
from pathlib import Path
from model import make,mj,np,K
from vision import capture

def run(output,steps):
 root=Path(output)/('DM-capture-'+uuid.uuid4().hex);root.mkdir(parents=True)
 summary=[]
 for i,objects in enumerate([[[0,-.12,0,'red']],[[.06,-.1,.4,'blue'],[-.06,-.15,0,'yellow']]]):
  cfg=dict(objects=objects);m=make(cfg);d=mj.MjData(m)
  d.qpos[:18]=[0,0,0,1.57,0,0,0,.044,.044]*2;d.ctrl[:]=d.qpos[np.r_[0:8,9:17]]
  trace=[]
  for step in range(steps):
   mj.mj_step(m,d)
   trace.append(dict(step=step+1,time=float(d.time),qpos=d.qpos.tolist(),qvel=d.qvel.tolist(),contacts=[[int(c.geom1),int(c.geom2),float(c.dist)] for c in d.contact]))
  f=root/f'{i}-trace.json';f.write_text(json.dumps(trace));data=dict(time=float(d.time),arm_q=d.qpos[:7],arm_qvel=d.qvel[:7])
  tcp=d.body('openarm_right_hand_tcp');data['eef']=tcp.xpos.copy();data['tcp_basis']=tcp.xmat.copy()
  with mj.Renderer(m,height=480,width=640) as renderer:
   for name in ['d415','d435']:
    rgb,z,T=capture(m,d,renderer,name);k=K[name]
    data[name]=rgb;data[name+'_z']=z;data[name+'_T']=T
    data[name+'_K']=np.array([[k['fx'],0,k['ppx']-.5],[0,k['fy'],k['ppy']-.5],[0,0,1.]])
  np.savez_compressed(root/f'{i}-cameras.npz',**data)
  summary.append(dict(condition=i,configuration=cfg,steps=steps,timestep_s=float(m.opt.timestep),time_s=float(d.time),trace_sha256=hashlib.sha256(f.read_bytes()).hexdigest(),camera_file=f'{i}-cameras.npz',intrinsics_source='model.K; fallback unless simulation/intrinsics.json present',contacts={str(j):m.geom(j).name for r in trace for c in r['contacts'] for j in c[:2]}))
 (root/'summary.json').write_text(json.dumps(summary,indent=2));print(root)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output');p.add_argument('--steps',type=int,default=500);a=p.parse_args()
 if a.steps<1:raise ValueError('steps')
 run(a.output,a.steps)
