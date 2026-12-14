"""Offline evaluator only: test release, residual finger contacts and prefix equivalence."""
from audit18e import *
from natural18j import directory
rows=lines= list(map(json.loads,Path('../../v18l/audit.jsonl').read_text().splitlines()))
for k in ['J','J3','J4','J5']:
 env=OffScreenRenderEnv(bddl_file_name=str((directory(k)/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
 try:
  env.seed(101);env.reset();e=env.env;m=e.sim.model
  ref='JD' if k=='J5' else 'JA'
  refp=R/read(R/(ref+'18f')/k/'run.json')['run']
  reftrace=trace(refp)
  for a in [v for v in rows if v['layout']==k]+[dict(run=refp.name,key=k+ref,steps=len(reftrace),group=ref)]:
   seq=trace(R/a['run'])[:a['steps']]
   if a['group'].startswith('L'):
    n=read(R/(a['group']+'18f')/k/'source.json')['step']
    assert all(seq[i]['state']==reftrace[i]['state'] and seq[i]['u']==reftrace[i]['u'] for i in range(n))
   contact=[];official=[]
   for s in seq[-5:]:
    env.set_init_state(np.array(s['state']))
    official.append(bool(env.check_success()))
    pairs=set()
    for c in e.sim.data.contact[:e.sim.data.ncon]:
     names=sorted(m.body_id2name(m.geom_bodyid[g]) or 'world' for g in (c.geom1,c.geom2))
     if any('orange_juice' in n for n in names):pairs.add(tuple(names))
    contact.append(sorted(pairs))
   print('CONTACT',json.dumps(dict(key=a['key'],run=a['run'],contact=contact,official=official,reference=refp.name)),flush=True)
 finally:env.close()
