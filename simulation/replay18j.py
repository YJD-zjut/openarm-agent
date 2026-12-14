"""Force archived approved prefix; no labels or model calls. Same RGB, masks and plans."""
from route18j import *
from natural18j import new
from recover18h import R,read,uid,put,Image,json
import sys,time
def replay(mode,k):
    source={'J':'IV','J3':'IX','J4':'JB','J5':'JB'}[k]
    p=R/read(R/(source+'18f')/k/'run.json')['run']
    task=Higher(mode,k)
    cfg,*_=task.setup();s=task.sim_class(cfg);task.sim=s
    put(task.slot/"run.json",dict(run=s.run.name))
    ev=dict(calls=[],termination='replay')
    args={c['id']:json.loads(c['function']['arguments']) for m in read(p/'history.json') for c in m.get('tool_calls',[]) if c['function']['name'] in ['locate_object','execute_grasp_attempt','place_on_support']}
    ids={}
    try:
        for c in read(p/'events.json')['calls']:
            n=c['tool'];old=c['result']
            if not c['schema']:continue
            a={x:ids.get(v,v) if type(v)==str else v for x,v in args.get(c['id'],{}).items()}
            if n=='locate_object':
                oid=old['id'];row=read(p/(oid+'.json'));src=row['source']
                rev=s.snap+a['camera']
                assert (p/(src['revision']+'.png')).read_bytes()==(s.run/(rev+'.png')).read_bytes()
                token=uid();src.update(snapshot_id=s.snap,revision=rev);row['id']=token
                (s.run/(token+'.png')).write_bytes((p/(oid+'.png')).read_bytes())
                put(s.run/(token+'.json'),row)
                s.scene.cache[rev,a['query'],tuple(a['box'])]=row,np.asarray(Image.open(s.run/(token+'.png')))>0
            if n=='place_on_support':
                put(task.slot/'source.json',dict(run=p.name,step=s.state()['steps'],forced=0))
            t=time.monotonic()
            # Use a placeholder list for the historical observation trigger only.
            z=task.call(s,n,a,dict(requests=[],calls=ev['calls']))
            ev['calls'].append(dict(tool=n,i=c['i'],args=a,result=z,s=time.monotonic()-t))
            if n=='place_on_support':break
            for x,y in [(old,z),(old.get('fresh_snapshot',{}),z.get('fresh_snapshot',{}))]:
                for field in ['snapshot_id','id']:
                    if field in x:ids[x[field]]=y[field]
            if 'center_xy_m' in old:assert old['center_xy_m']==z['center_xy_m']
            for x,y in zip(old.get('preview',{}).get('options',[]),z.get('preview',{}).get('options',[]),strict=True):
                assert x['contact_m']==y['contact_m']
                ids[x['preview_id']]=y['preview_id']
    finally:
        put(s.run/'events.json',ev);s.close()
if __name__=='__main__':
    for k in ('J','J3'):replay('JA',k)
