"""Paired engineering replay. No model calls or evaluator access in actor."""
from trial18 import *
from route17c import Route
from stats17b import R,read,lines
class Mid(Route):
    def path(self,key):
        self.explicit=()
        try:return super().path(key)
        except ValueError as ex:
            if str(ex)!='segment_exceeds_500mm':raise
        c,h,_=self.items[key]
        self.explicit=[(self.data['eef']+np.r_[c+self.carry[0],h+.102])/2]
        return super().path(key)
def branch(key,src):
    p=R/read(src/key/'run.json')['run']
    if not (p/'route.jsonl').exists():return
    route=lines(p/'route.jsonl')[0]
    if not route['via']:return
    task=Planned(root,key,dict(initial=int(key[1:]),suite12='D'),'replay',None)
    task.setup()
    s=Mid(dict(initial=int(key[1:]),suite12='D'))
    out=dict(key=key,source=p.name,run=s.run.name,events=[])
    ids={}
    try:
        calls={t['id']:t for m in read(p/'history.json') for t in m.get('tool_calls') or []}
        for c in read(p/'events.json')['calls']:
            n=c['tool'];r=c['result']
            if not c['schema'] or not any(k in r for k in ('snapshot_id','id','options','before')):continue
            if n not in ('get_robot_snapshot','locate_object','prepare_grasp_preview','execute_grasp_attempt','place_on_support'):continue
            a=json.loads(calls[c['id']]['function']['arguments'])
            for k,v in list(a.items()):
                if k.endswith('_id'):a[k]=ids[v]
            if n=='place_on_support':
                out['prefix']=s.state()['steps']
                center,high,opt=s.items[a['target_id']]
                orig=next(x['result'] for x in read(p/'events.json')['calls'] if ids.get(x['result'].get('id'))==a['target_id'])
                out['reseg_mm']=float(1000*np.linalg.norm(np.r_[center,high]-np.r_[orig['center_xy_m'],orig['high_m']]))
                s.items[a['target_id']]=(np.array(orig['center_xy_m']),orig['high_m'],opt)
            z=task.call(s,n,a,None)
            out['events'].append([n,a,z])
            for k in ['snapshot_id','id']:
                if k in r:ids[r[k]]=z[k]
            for x,y in zip(r.get('options',[]),z.get('options',[])):ids[x['preview_id']]=y['preview_id']
            if n=='place_on_support':break
    except Exception:out['error']=traceback.format_exc()
    finally:
        s.close()
        print(key,s.run.name,out.get('error') or out['events'][-1][-1],flush=True)
        with (root/'pairs.jsonl').open('a') as f:print(json.dumps(out),file=f)
if __name__=='__main__':
    root=R/'M18'
    root.mkdir(exist_ok=True)
    for key in sys.argv[1:]:
        if (root/'pairs.jsonl').exists():assert key not in [x['key'] for x in lines(root/'pairs.jsonl')]
        branch(key,R/('P17c' if key in ('D31','D23') else 'V18'))
