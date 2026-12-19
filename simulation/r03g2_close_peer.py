"""Scientist offline cross-check of fresh OpenArm runs. No simulation step or model query."""
import json,gzip,hashlib,sys
from pathlib import Path
import numpy as np
from model import make

def review(path):
 p=Path(path);cfg=json.loads((p/'config.json').read_bytes());m=make(cfg)
 a=np.load(p/'physics.npz');bid=m.body('object0').id;j=int(m.body_jntadr[bid]);q=int(m.jnt_qposadr[j]);v=int(m.jnt_dofadr[j]);mass=float(m.body_mass[bid])
 t=a['time'];z=a['qpos'][:,q+2]
 assert np.isfinite(a['qpos']).all() and np.all(np.diff(t)>0)
 raw=[r for r in map(json.loads,gzip.open(p/'solve.jsonl.gz')) if r['target']=='block0']
 assert all(r['run']==p.name and r['frame']=='world' for r in raw)
 assert all(x['post_s']==y['solve_s'] for x,y in zip(raw,raw[1:]))
 post={r['post_s']:r for r in raw};pre={r['solve_s']:r for r in raw}
 velocity_error=[];position_error=[]
 for index,time in enumerate(t):
  assert float(time) in post
  velocity_error.append(abs(float(a['qvel'][index,v+2])-post[float(time)]['z_post_m_s']))
  if float(time) in pre:position_error.append(float(np.linalg.norm(a['qpos'][index,q:q+3]-pre[float(time)]['xyz_m'])))
 assert max(velocity_error)==0
 forward=[];reverse=[];missing=0;table=0;hand=0
 for r in raw:
  f=[]
  for c in r['contacts']:
   if c['force_N'] is None:missing+=1
   else:
    force=np.array(c['force_N']);assert np.isfinite(force).all();f.append(force[2])
  force=sum(f);dv=(r['z_post_m_s']-r['z_pre_m_s'])/(r['post_s']-r['solve_s'])
  forward.append(mass*dv-mass*m.opt.gravity[2]-force)
  reverse.append(mass*dv-mass*m.opt.gravity[2]+force)
  table+=any(c['role']=='table' and c['force_N'] is not None for c in r['contacts'])
  hand+=any(c['role']=='hand' and c['force_N'] is not None for c in r['contacts'])
 ops=json.loads((p/'operations.json').read_bytes());dev=json.loads((p/'developer.json').read_bytes())
 return dict(run=p.name,physics_samples=len(t),integration_samples=len(raw),mass_kg=mass,
   sampled_lift_mm=float((z.max()-z[0])*1000),sampled_final_delta_mm=((a['qpos'][-1,q:q+3]-a['qpos'][0,q:q+3])*1000).tolist(),
   qvel_samples_compared=len(velocity_error),qvel_max_error=max(velocity_error),cached_pre_position_max_error_m=max(position_error,default=None),force_balance_max_abs_N=float(max(map(abs,forward))),reversed_force_balance_max_abs_N=float(max(map(abs,reverse))),
   unsolved_contacts=missing,table_contact_samples=table,hand_contact_samples=hand,
   tool_calls=[dict(tool=x['tool'],status=x.get('result',{}).get('status'),exception=x.get('exception')) for x in dev['calls']],
   operations=len(ops),raw_sha256={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in [p/'physics.npz',p/'solve.jsonl.gz',p/'operations.json',p/'developer.json',p/'config.json']})
if __name__=='__main__':
 result=[review(p) for p in sys.argv[1:]]
 print(json.dumps(result,indent=2))
 for r in result:print(r['run'],r['sampled_lift_mm'],r['force_balance_max_abs_N'],r['reversed_force_balance_max_abs_N'],file=sys.stderr)
