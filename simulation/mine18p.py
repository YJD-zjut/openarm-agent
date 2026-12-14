"""Offline only. Restore archived MuJoCo states and audit contact at the image boundary."""
from oracle13 import *
import hashlib,collections
R=Path('runs');D=Path('../../v18p')
def read(p):return json.loads(p.read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
groups=collections.defaultdict(list)
for f in sorted(R.glob('*18f/*/run.json')):
 p=R/read(f)['run']
 if not (p/'events.json').exists():continue
 cfg=read(p/'config.json')
 if cfg.get('fixture14'):groups[cfg['fixture14']].append((str(f.parent),p))
with (D/'audit.jsonl').open('w') as out:
 for n,items in sorted(groups.items()):
  scene=R/'cross14'/str(n)
  env=OffScreenRenderEnv(bddl_file_name=str((scene/'task.bddl').resolve()),camera_heights=384,camera_widths=384,camera_depths=True)
  try:
   env.seed(101);env.reset();e=env.env;m=e.sim.model
   for slot,p in items:
    calls=read(p/'events.json')['calls']
    trace=[json.loads(l) for l in (p/'evaluation/trace.jsonl').read_text().splitlines()]
    for i,c in enumerate(calls):
     if c['tool']!='execute_grasp_attempt':continue
     r=c['result'];row=dict(slot=slot,run=p.name,fixture=n,turn=c['i'],reason='incomplete')
     def audit():
      if r.get('status')!='motion_completed':return
      a,b=[r[k]['steps'] for k in ('before','after')]
      snaps={}
      for v in calls:
       s=v['result'];s=s.get('fresh_snapshot',s)
       if 'snapshot_id' in s and 'steps' in s:snaps[s['steps']]=s['snapshot_id']
      row.update(a=a,b=b,reason='no_exact_images')
      if a not in snaps or b not in snaps:return
      files=[snaps[t]+cam+'.png' for t in [a,b] for cam in ['agentview','robot0_eye_in_hand']]
      if not all((p/f).exists() for f in files):return
      def pos(t):
       e.sim.set_state_from_flattened(np.array(trace[t-1]['state']));e.sim.forward()
       return {k:e.sim.data.body_xpos[j].copy() for k,j in e.obj_body_id.items()}
      start=pos(a);evidence=[]
      for t in range(b-4,b+1):
       now=pos(t);contacts=set()
       for d in e.sim.data.contact[:e.sim.data.ncon]:
        ns=[m.body_id2name(m.geom_bodyid[g]) or '' for g in (d.geom1,d.geom2)]
        if any('gripper' in x for x in ns):contacts.update(ns)
       raised={k:round(float((now[k]-v)[2]*1000),3) for k,v in start.items()}
       hit=[k for k in raised if k+'_main' in contacts and raised[k]>50]
       evidence.append((hit,raised))
      row.update(reason='ambiguous',evidence=evidence)
      hit=evidence[0][0]
      if len(hit)!=1 or not all(h==hit and all(z<10 for k,z in heights.items() if k!=hit[0]) for h,heights in evidence):return
      row.update(reason='verified',item=hit[0],files=files,images=[sha((p/f).read_bytes()) for f in files],layout=sha(np.array(trace[9]['state']).tobytes()),state=sha(np.array(trace[b-1]['state']).tobytes()))
     audit();print(json.dumps(row),file=out,flush=True)
  finally:env.close()
