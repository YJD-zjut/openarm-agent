"""Replay baseline until first lift and insert a fallible local review."""
from review18n import read,local
from recover18h import uid,put,Image,np
from collect18m import *
from acquire19a import acquire
R=Path("runs")
B=Path('../../v19d')
def resume(k,mode,review):
 p=R/read(R/'QA18f'/k/'run.json')['run']
 old=read(p/'events.json')['calls']
 end,node=next((i,c) for i,c in enumerate(old) if c['tool']=='execute_grasp_attempt' and 'fresh_snapshot' in c['result'])
 assert all(i==c['i'] for i,c in enumerate(old[:end+1]))
 pre=False
 class Live(Higher):
  checked=False
  def call(self,s,name,a,e):
   i=len(e['requests'])-1
   if i>end:return super().call(s,name,a,e)
   assert old[i]['tool']==name
   ref=old[i]['result']
   if name=='locate_object' and 'id' in ref:
    oid=ref['id'];row=read(p/(oid+'.json'));source=row['source']
    rev=s.snap+a['camera']
    assert (p/(source['revision']+'.png')).read_bytes()==(s.run/(rev+'.png')).read_bytes()
    token=uid();source.update(snapshot_id=s.snap,revision=rev);row['id']=token
    (s.run/(token+'.png')).write_bytes((p/(oid+'.png')).read_bytes())
    put(s.run/(token+'.json'),row)
    s.scene.cache[rev,a['query'],tuple(a['box'])]=row,np.asarray(Image.open(s.run/(token+'.png')))>0
   z=super().call(s,name,a,e)
   for x,y in [(ref,z),(ref.get('fresh_snapshot',{}),z.get('fresh_snapshot',{}))]:
    for field in ['id','snapshot_id']:
     if field in x:ids[x[field]]=y[field]
    for u,v in zip(x.get('preview',{}).get('options',[]),y.get('preview',{}).get('options',[]),strict=True):
     assert u['contact_m']==v['contact_m']
     ids[u['preview_id']]=v['preview_id']
   if 'error' in ref:assert ref['error']==z['error']
   if i==end:
    for cam in self.cameras:
     sid=args['snapshot_id'] if pre else ref['fresh_snapshot']['snapshot_id']
     assert (p/(sid+cam+'.png')).read_bytes()==(s.run/(s.snap+cam+'.png')).read_bytes()
    self.checked=True
    if review is not None:z['independent_visual_review']={'proposed_region_matches_requested_target' if pre else 'held_item_matches_requested_target':review,'source':'fallible visual estimate, not ground truth'}
   return z
 inst=Live(mode,k);ids={}
 inst.system=read(p/'0.request.json')['messages'][0]['content']
 put(inst.slot/'fork.json',dict(parent=p.name,turn=end,step=old[0]['result']['steps'] if pre else node['result']['after']['steps'],review=review))
 def model(d):
  i=sum(x['role']=='assistant' for x in d['messages'])
  if i>end:
   assert inst.checked
   return local(d)
  out=read(p/f'{i}.response.json');out.pop('usage',None);out['origin']='fixed'
  for c in out['choices'][0]['message']['tool_calls']:
   for x,y in ids.items():c['function']['arguments']=c['function']['arguments'].replace(x,y)
  return out
 run(k,model=model,experiment=inst)
 assert inst.checked
 print('END',k,mode,read(inst.sim.run/'events.json')['termination'],flush=True)
if __name__=='__main__':
 rows=[json.loads(l) for l in (B/'reviews.jsonl').read_text().splitlines()]
 for k in sys.argv[1:]:
  done={}
  for mode in ('DD','DN','DT'):
   r,=[z for z in rows if z['mode']==mode and z['k']==k and not z['blank']]
   advice=r['advice']
   if advice not in done:
    resume(k,mode,advice)
    done[advice]=mode
   print('LINK',k,mode,advice,done[advice],flush=True)
