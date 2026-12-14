"""Audit wrong-item table returns in the matched MB/P5 fork. No access during decisions."""
import sys
from oracle13 import *
R=Path('runs')
env=OffScreenRenderEnv(bddl_file_name=str((R/'cross14/1842/task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
try:
 env.seed(101);env.reset();e=env.env;m=e.sim.model
 for name in sys.argv[1:]:
  p=R/json.loads((R/(name+'18f')/'P5/run.json').read_text())['run']
  t=list(map(json.loads,(p/'evaluation/trace.jsonl').read_text().splitlines()))
  calls=json.loads((p/'events.json').read_text())['calls']
  move=next(c['result'] for c in calls if c['tool']=='place_on_support' and 'after' in c['result'])
  stop=move['after']['steps'];rows=[]
  for v in t[stop-5:stop]:
   env.set_init_state(np.array(v['state']));contacts=set()
   for c in e.sim.data.contact[:e.sim.data.ncon]:
    names=[m.body_id2name(m.geom_bodyid[g]) or 'world' for g in (c.geom1,c.geom2)]
    if 'bbq_sauce_1_main' in names:contacts.update(n for n in names if n!='bbq_sauce_1_main')
   rows.append(dict(step=v['step'],xyz=e.sim.data.body_xpos[e.obj_body_id['bbq_sauce_1']].tolist(),contacts=sorted(contacts)))
  print('RETURN',json.dumps(dict(name=name,step=stop,status=move['status'],opened=move['after']['opening_m'],range_mm=float(np.linalg.norm(np.ptp([x['xyz'] for x in rows],axis=0))*1000),rows=rows)))
finally:env.close()
