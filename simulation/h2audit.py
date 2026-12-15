"""Read-only historical adapter. Never imports a controller or simulator."""
from pathlib import Path
import hashlib,json,math
from harness01.shadow import replay,read
R=Path('runs')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def audit(k):
 p=R/read(R/'QA18f'/k/'run.json')['run']
 e=read(p/'events.json')
 lookup={(r['turn'],a['id']):(r,a) for r in replay(p) for a in r['actions']}
 routes=[json.loads(l) for l in (p/'route.jsonl').read_text().splitlines()]
 snap=None
 objects={};plans={}
 for c in e['calls']:
  i=c['i'];r,a=lookup[i,c['id']]
  z=c['result'];args=a['args']
  if c['tool']=='locate_object' and 'id' in z:
   oid=z['id'];row=read(p/(oid+'.json'))
   src=row['source']
   assert row['id']==oid and args['snapshot_id']==src['snapshot_id']==snap
   assert src['camera']==args['camera']
   assert oid not in objects
   objects[oid]=dict(run=p.name,snap=snap,turn=i,request=r['request_sha256'],object_id=oid,
       rgb=sha(p/(src['revision']+'.png')),mask=sha(p/(oid+'.png')),record=sha(p/(oid+'.json')),args=args,center=z['center_xy_m'])
   for opt in z.get('preview',{}).get('options',[]):
    assert opt['preview_id'] not in plans
    plans[opt['preview_id']]=oid
  if 'after' in z:
   key=plans.get(args['preview_id']) if 'preview_id' in args else args.get('target_id')
   src=objects.get(key)
   if not src or src['snap']!=snap or src['run']!=p.name or a['stale']:raise ValueError('broken or stale binding')
   rec=dict(case=k,turn=i,actor=r['origin'],model=r['model'],request=r['request_sha256'],response=sha(p/f'{i}.response.json'),source=src,tool=c['tool'],params=args,receipt=z['status'],reason=z['reason'],steps=z['after']['steps'],operation=z['operation_number'])
   if c['tool']=='place_on_support':
    route,=[v for v in routes if v['op']==z['operation_number']]
    end=route['end'][:];end[2]-=.04
    d=math.dist(route['start'],end)
    eligible=end[2]>=route['start'][2]
    expected=2 if d>.5 else int(eligible and d>.30)
    assert expected==len(route['via'])
    rec.update(parent_distance=d,height_ok=eligible,route=route,branch=['direct','segment','auto'][expected])
   yield rec
   snap=None
  snap=z.get('fresh_snapshot',z).get('snapshot_id',snap)
if __name__=='__main__':
 for k in ('P7','P8','J7','J8'):
  for row in audit(k):print(json.dumps(row))
