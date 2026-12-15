"""Offline-only first-grasp alternatives. No model calls or evaluation access."""
from collect18m import *
from unified10 import uid,put
from PIL import Image
import numpy as np
R=Path("runs")
def read(p):return json.loads(p.read_text())
assert Path.cwd().parent.name in ('a20','a21','a22')
k=sys.argv[1]
cases[k]=2000+int(k[1:]),cases[k[0]][1],0
base=R/read(R/'QA18f'/k/'run.json')['run']
cross=len(sys.argv)>3 and sys.argv[3]=='QB'
p=R/read(R/'QB18f'/k/'run.json')['run'] if cross else base
old=read(p/'events.json')['calls']
end=next((i for i,c in enumerate(old) if c['tool']=='execute_grasp_attempt' and 'after' in c['result']),None)
if end is None or old[end]['result']['before']['steps']!=10:sys.exit()
assert old[end]['result']['before']['steps']==10
def arg(i):
 c=old[i]
 j=sum(q['i']==c['i'] for q in old[:i])
 return json.loads(read(p/f"{c['i']}.response.json")['choices'][0]['message']['tool_calls'][j]['function']['arguments'])
pick=arg(end)['preview_id']
groups=[c['result'].get('preview',c['result']).get('options',[]) for c in old[:end]]
opts=next(g for g in groups[::-1] if any(u['preview_id']==pick for u in g))
if len(sys.argv)==2:
 j=next(i for i,u in enumerate(opts) if u['preview_id']==pick)
 for r in ([j,(j+1)%len(opts)] if len(opts)>1 else [j]):print(r)
 sys.exit()
rank=int(sys.argv[2])
mode='YZ' if cross else 'X'+chr(65+rank)
inst=task(mode,k)
inst.setup()
s=inst.sim_class(read(p/'config.json'))
ids={}
events={'requests':[], 'calls':[]}
try:
 for i,c in enumerate(old[:end+1]):
    events['requests'].append(i)
    ref=c['result']
    fn=read(p/f'{c["i"]}.response.json')['choices'][0]['message']['tool_calls'][sum(q['i']==c['i'] for q in old[:i])]['function']
    args=fn['arguments']
    for x,y in ids.items():args=args.replace(x,y)
    a=json.loads(args)
    name=fn['name']
    assert name==c['tool']
    if name=='locate_object' and 'id' in ref:
        oid=ref['id'];row=read(p/(oid+'.json'));source=row['source']
        rev=s.snap+a['camera']
        assert (p/(source['revision']+'.png')).read_bytes()==(s.run/(rev+'.png')).read_bytes()
        token=uid();source.update(snapshot_id=s.snap,revision=rev);row['id']=token
        (s.run/(token+'.png')).write_bytes((p/(oid+'.png')).read_bytes())
        put(s.run/(token+'.json'),row)
        s.scene.cache[rev,a['query'],tuple(a['box'])]=row,np.asarray(Image.open(s.run/(token+'.png')))>0
    if i==end:a['preview_id']=ids[opts[rank]['preview_id']]
    try:z=inst.call(s,name,a,events)
    except ValueError as err:
        if i>=end or name!="locate_object" or ref.get("error")!=str(err):raise
        z=dict(error=str(err))
    if i<end:
        for field in ['id','snapshot_id']:
            if field in ref:ids[ref[field]]=z[field]
        for u,v in zip(ref.get('preview',c['result']).get('options',[]),z.get('preview',z).get('options',[]),strict=True):
            assert u['contact_m']==v['contact_m']
            ids[u['preview_id']]=v['preview_id']
    events['calls'].append(dict(i=c['i'],tool=name,args=a,result=z))
finally:
 s.close()
 put(s.run/'events.json',events)
 put(inst.slot/'run.json',dict(run=s.run.name))
 put(inst.slot/'fork.json',dict(parent=base.name,donor=p.name,step=10,rank=rank,choice=opts[rank]['preview_id'],original=pick))
if opts[rank]['preview_id']==pick:
 t='evaluation/trace.jsonl'
 assert (p/t).read_bytes().startswith((s.run/t).read_bytes())
 assert z['after']['steps']==old[end]['result']['after']['steps']
