"""Development replay of DD/P8. No model calls. Only run in scratch copy."""
from fork19d import *
import os
assert Path.cwd().parent.name == "v19e"
p=R/read(R/'DD18f/P8/run.json')['run']
old=read(p/'events.json')['calls']
assert len(old)==11
inst=Higher(sys.argv[1],'P8')
inst.setup()
s=inst.sim_class(read(p/'config.json'))
ids={}
events={'requests':[], 'calls':[]}
try:
 for i,c in enumerate(old):
    events['requests'].append(i)
    ref=c['result']
    fn=read(p/f'{i}.response.json')['choices'][0]['message']['tool_calls'][0]['function']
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
    if i==10 and sys.argv[2] in ("visual","tight","via"):
        def ask(tool,**kw):
            out=inst.call(s,tool,kw,events)
            events['calls'].append(dict(i=len(events['calls']),tool=tool,args=kw,result=out))
            print(tool,str(out)[:320],flush=True)
            return out
        row=ask("locate_object",camera="agentview",query="chocolate pudding",snapshot_id=s.snap,box=[222,455,298,550] if sys.argv[2]=="visual" else [232,465,292,505])
        if row["preview"]["options"]:
            result=ask(name,preview_id=row["preview"]["options"][0]["preview_id"],after_operation=s.ops)
            if result["status"]=="motion_completed":
                area=ask("locate_object",camera="agentview",query="basket",snapshot_id=s.snap,box=[540,390,830,690])
                ask("place_on_support",snapshot_id=s.snap,target_id=area["id"],after_operation=s.ops)
        break
    if i==10 and sys.argv[2]=="alternate":
        a["preview_id"]=events["calls"][9]["result"]["preview"]["options"][1]["preview_id"]
    z=inst.call(s,name,a,events)
    for x,y in [(ref,z),(ref.get('fresh_snapshot',{}),z.get('fresh_snapshot',{}))]:
        for field in ['id','snapshot_id']:
            if field in x:ids[x[field]]=y[field]
        for u,v in zip(x.get('preview',{}).get('options',[]),y.get('preview',{}).get('options',[]),strict=True):
            assert u['contact_m']==v['contact_m']
            ids[u['preview_id']]=v['preview_id']
    events['calls'].append(dict(i=i,tool=name,result=z))
    print(i,name,z.get('status'),z.get('reason'),flush=True)
finally:
 s.close()
 put(s.run/'events.json',events)
 put(inst.slot/'run.json',dict(run=s.run.name))
 put(inst.slot/'fork.json',dict(parent=read(R/'QA18f/P8/run.json')['run'],step=96))
t='evaluation/trace.jsonl'
before=(p/t).read_bytes()
n=168 if sys.argv[2]!="original" else 230
assert len(before.splitlines())==230 and (s.run/t).read_bytes().splitlines()[:n]==before.splitlines()[:n]
print("matched",n,len((s.run/t).read_bytes().splitlines()))
