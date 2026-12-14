from audit18e import *
from natural18j import directory
for k in ['J','J3','J4','J5']:
 env=OffScreenRenderEnv(bddl_file_name=str((directory(k)/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
 try:
  env.seed(101);env.reset()
  for g in ['LA','LB','LC','LD','LE']+(['JB','JC'] if k in ('J4','J5') else []):
   slot=R/(g+'18f')/k
   p=R/read(slot/'run.json')['run']
   r=next(c['result'] for c in read(p/'events.json')['calls'] if c['tool']=='place_on_support')
   n=r['after']['steps']; seq=trace(p)[:n];assert len(seq)==n<=230
   if g.startswith('L'):
    q=read(slot/'source.json');orig=trace(R/q['run'])
    assert all(seq[i]['state']==orig[i]['state'] and seq[i]['u']==orig[i]['u'] for i in range(q['step']))
   poses=[];flags=[]
   for s in seq[-5:]:
    env.set_init_state(np.array(s['state']))
    flag=bool(env.check_success());assert flag==s['success']
    flags.append(flag)
    poses.append([env.sim.data.body_xpos[env.env.obj_body_id[x]].copy() for x in ['orange_juice_1','basket_1']])
   drift=float(np.linalg.norm(np.ptp(poses,axis=0),axis=1).max()*1000)
   print('ROW',json.dumps(dict(key=k+g,layout=k,group=g,run=p.name,steps=n,opening=r['after']['opening_m'],status=r['status'],reason=r['reason'],official=flags[-1],steady=len(set(flags))==1 and drift<3,drift=drift,xy=((poses[-1][0]-poses[-1][1])*1000).tolist(),opened=any(x['u'][-1]<0 for x in seq[r['before']['steps']:]))),flush=True)
 finally:env.close()
