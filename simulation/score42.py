"""Independent evaluation. No actuator or actor imports of evaluator."""
from oracle13 import *
import sys,hashlib
R=Path('runs')
def read(p):return json.loads(p.read_text())
def trace(p):return list(map(json.loads,(p/'evaluation/trace.jsonl').read_text().splitlines()))
for arg in sys.argv[1:]:
 mode,k=arg.split('/')
 src=('K' if k[0]=='B' else 'B')+k[1:]
 folder=Path('../../d42')/src
 data=read(folder/'index.json')
 assert data['goal']==k and data['max_delta']==0 and data['mismatch']==0
 slot=R/(mode+'18f')/src
 p=R/read(slot/'run.json')['run'];assert data['run']==p.name;t=list(map(json.loads,(folder/'trace.jsonl').read_text().splitlines()));events=read(p/'events.json')
 assert mode=='YA'
 cfg=read(R/read(R/'YA18f'/k/'run.json')['run']/'config.json');scene=R/'cross14'/str(cfg['fixture14'])
 target={'B':'bbq_sauce_1','P':'chocolate_pudding_1','U':'butter_1','K':'ketchup_1','J':'orange_juice_1'}[k[0]]
 assert target in (scene/'task.bddl').read_text().split('(:goal')[-1]
 env=OffScreenRenderEnv(bddl_file_name=str((scene/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
 try:
  env.seed(101);env.reset();e=env.env;m=e.sim.model
  assert len(t)<=230
  act=[c for c in events['calls'] if c['tool'] in ('execute_grasp_attempt','place_on_support') and 'after' in c['result']]
  check={len(t)}|{i for c in act for i in range(c['result']['after']['steps']-4,c['result']['after']['steps']+1)}
  obs=[]
  for i,v in enumerate(t,1):
   state=np.array(v['state'])
   if i in check:
    env.set_init_state(state)
    assert bool(env.check_success())==v['success']
   else:
    env.sim.set_state_from_flattened(state);env.sim.forward()
   pos={n:e.sim.data.body_xpos[j].copy() for n,j in e.obj_body_id.items()}
   if i==10:start=pos
   other=set();gripped=set();basket_contacts=set()
   for c in e.sim.data.contact[:e.sim.data.ncon]:
    names=[m.body_id2name(m.geom_bodyid[g]) or 'world' for g in (c.geom1,c.geom2)]
    if any(n.startswith("basket_1") for n in names):basket_contacts.update(n for n in names if not n.startswith("basket_1"))
    if any('gripper' in n for n in names):gripped.update(n for n in names if 'gripper' not in n)
    if any(n.startswith(target+'_') for n in names):other.update(n for n in names if not n.startswith(target+'_'))
   if i>=10:
    obs.append(dict(step=i,disturb_mm={n:float(np.linalg.norm(pos[n]-start[n])*1000) for n in pos if n!=target},basket_contacts=sorted(basket_contacts),gripped=sorted(gripped),rise={n:round(float((pos[n]-start[n])[2]*1000),2) for n in pos},other=sorted(other),jaw=any('gripper' in n for n in other),basket=any(n.startswith('basket_1') for n in other),lift=round(float((pos[target]-start[target])[2]*1000),3),xyz=np.r_[pos[target],pos['basket_1']].tolist(),other_up=max(float((pos[n]-start[n])[2]*1000) for n in pos if n!=target),official=v['success']))
  stats=[];held=False
  for c in act:
   r=c['result'];a=r['before']['steps'];b=r['after']['steps'];last=obs[b-14:b-9];assert len(last)==5 and last[-1]['step']==b
   cmd=t[a:b];completed=r['status']=='motion_completed'
   info=dict(turn=c['i'],tool=c['tool'],steps=b,completed=completed,reason=r.get('reason'),lift=last[-1]['lift'],contact=sum(z['jaw'] for z in last),basket=sum(z['basket'] for z in last))
   if c['tool']=='execute_grasp_attempt':
    held=completed and all(z['jaw'] and z['lift']>50 and 'floor' not in z['other'] for z in last) and max(z['other_up'] for z in obs[:b-9])<10
    info['eligible_lift']=held
   else:
    dr=float(np.linalg.norm(np.ptp([z['xyz'] for z in last],axis=0).reshape(2,3),axis=1).max()*1000)
    release=next((j for j,v in enumerate(cmd) if v['u'][-1]<0),None)
    clear=(np.array(r['after']['position_world_m'])[2]-last[-1]['xyz'][2])*1000
    info.update(drift=dr,open_index=release,clear_mm=clear,placed=bool(held and completed and dr<3 and release is not None and clear>80 and r['after']['opening_m']>.07 and all(z['basket'] and not z['jaw'] and z['official'] for z in last)))
   stats.append(info)
  print('MROW',json.dumps(dict(mode=mode,key=k,run=p.name,source=src,trace_sha=hashlib.sha256((folder/'trace.jsonl').read_bytes()).hexdigest(),steps=len(t),official=t[-1]['success'],actions=stats,track=obs)),flush=True)
 finally:env.close()
