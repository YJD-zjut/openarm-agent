"""Matched, guarded Panda suffixes. Only actor-visible historical data."""
from review18n import *
from recover18h import uid,put,Image,np
def resume(key,n,prefix='N',body=None):
 p=src(key);k=key[2:];old=read(p/'events.json')['calls']
 end=next(c['i'] for c in old if c['tool']=='execute_grasp_attempt')
 assert all(i==c['i'] for i,c in enumerate(old[:end+1]))
 review=(N/(key+('q' if n==1 else 'g')+'.txt')).read_text() if n!=3 else None
 class Live(Higher):
  def setup(self):
   cfg,tools,text,limit=super().setup()
   if prefix in ('NC','NF'):
    next(t["function"] for t in tools if t["function"]["name"]=="place_on_support")["description"]+=" target_id 指本快照 locate_object 返回的支撑区域 id，或 additional_visible_table_region.id（仅桌面空地，非容器）。运动使旧 id 失效。定位并不证明适合放置。"
   return cfg,tools,text,limit
  def call(self,s,name,a,e):
   i=len(e['requests'])-1
   if i>end:return super().call(s,name,a,e)
   assert old[i]['tool']==name
   if name=='locate_object':
    oid=old[i]['result']['id'];row=read(p/(oid+'.json'));source=row['source']
    rev=s.snap+a['camera']
    assert (p/(source['revision']+'.png')).read_bytes()==(s.run/(rev+'.png')).read_bytes()
    token=uid();source.update(snapshot_id=s.snap,revision=rev);row['id']=token
    (s.run/(token+'.png')).write_bytes((p/(oid+'.png')).read_bytes())
    put(s.run/(token+'.json'),row)
    s.scene.cache[rev,a['query'],tuple(a['box'])]=row,np.asarray(Image.open(s.run/(token+'.png')))>0
   z=super().call(s,name,a,e)
   ref=old[i]['result']
   for x,y in [(ref,z),(ref.get('fresh_snapshot',{}),z.get('fresh_snapshot',{}))]:
    for field in ['id','snapshot_id']:
     if field in x:ids[x[field]]=y[field]
    for u,v in zip(x.get('preview',{}).get('options',[]),y.get('preview',{}).get('options',[]),strict=True):
     assert u['contact_m']==v['contact_m']
     ids[u['preview_id']]=v['preview_id']
   if i==end:
    for cam in self.cameras:
     assert (p/(ref['fresh_snapshot']['snapshot_id']+cam+'.png')).read_bytes()==(s.run/(s.snap+cam+'.png')).read_bytes()
    assert ref['after']==z['after']
    self.checked=True
    if review:z['independent_visual_review']={'held_item_matches_requested_target':review,'source':'fallible second reading of before/after camera pairs, not ground truth'}
   return z
 if body is not None:Live.sim_class=body
 inst=Live(prefix+str(n)+key[:2],k);ids={}
 inst.system=read(p/'0.request.json')['messages'][0]['content']
 put(inst.slot/'fork.json',dict(parent=p.name,turn=end,step=old[end]['result']['after']['steps'],review=review))
 def model(d):
  i=sum(x['role']=='assistant' for x in d['messages'])
  if i>end:
   assert inst.checked
   if n>=3:
    for attempt in range(3):
     r=ask(d,inst.sim.run/(f'cloud{i}'+('_retry'+str(attempt) if attempt else '')),True)
     if 'error' not in r:break
    return r
   return local(d)
  r=read(p/f'{i}.response.json');r.pop('usage',None);r['origin']='fixed'
  for c in r['choices'][0]['message']['tool_calls']:
   for x,y in ids.items():c['function']['arguments']=c['function']['arguments'].replace(x,y)
  return r
 run(k,model=model,experiment=inst)
 assert inst.checked
 print('END',key,n,read(inst.sim.run/'events.json')['termination'],flush=True)
if __name__=='__main__':
 for s in sys.argv[1:]:resume(s[1:],int(s[0]))
