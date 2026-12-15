"""Isolated deterministic replay. No access to evaluation, model API or robot."""
from acquire19a import acquire
from replay18j import Higher,R,read,put,uid,Image,np,json,sys,time
from route18j import Raised
from harness01.ledger import Episode
from h2audit import sha

class Offset(Raised):
    def path(self,key):
        raw=self.items[key]
        try:
            self.items[key]=(raw[0]+self.offset,raw[1],raw[2])
            return super().path(key)
        finally:
            self.items[key]=raw

def offset(s,box,key,mode):
    center=s.items[key][0]
    target=np.asarray(read(s.run/(key+'.json'))['geometry']['aabb_m'])[:,:2]
    held=np.asarray(box)[:,:2]
    assert target.shape==held.shape==(2,2) and np.isfinite([target,held]).all()
    radius=np.linalg.norm(held[1]-held[0])/2
    border=min(np.min(center-target[0]),np.min(target[1]-center))
    direction=s.data['eef'][:2]-center-s.carry[0]
    limit=np.clip(border-radius-.015,0,.03)
    v={'TC':0,'TS':0,'TN':1,'TF':-1}[mode]*limit*direction/max(np.linalg.norm(direction),1e-9)
    put(s.run/'estimate.json',dict(border=float(border),radius=float(radius),offset=v.tolist()))
    return v

def replay(mode,k):
    p=R/read(R/'QA18f'/k/'run.json')['run']
    task=Higher(mode,k)
    cfg,*_=task.setup()
    s=(Raised if mode in ('TC','TS') else Offset)(cfg);task.sim=s
    put(task.slot/'run.json',dict(run=s.run.name))
    ev=dict(calls=[],termination='replay')
    log=None if mode=='TC' else Episode(s.run,body='Panda',policy='QA-replay',capability=mode,episode=s.run.name)
    ids={};boxes={}
    try:
        for c in read(p/'events.json')['calls']:
            n=c['tool'];old=c['result']
            assert c['schema']
            request=p/f"{c['i']}.request.json"
            answer=read(p/f"{c['i']}.response.json")
            func,=[u['function'] for u in answer['choices'][0]['message']['tool_calls'] if u['id']==c['id']]
            assert func['name']==n
            a={x:ids.get(v,v) if type(v)==str else v for x,v in json.loads(func['arguments']).items()}
            if n=='locate_object':
                oid=old['id'];row=read(p/(oid+'.json'));src=row['source']
                rev=s.snap+a['camera']
                assert (p/(src['revision']+'.png')).read_bytes()==(s.run/(rev+'.png')).read_bytes()
                token=uid();src.update(snapshot_id=s.snap,revision=rev);row['id']=token
                (s.run/(token+'.png')).write_bytes((p/(oid+'.png')).read_bytes())
                put(s.run/(token+'.json'),row)
                s.scene.cache[rev,a['query'],tuple(a['box'])]=row,np.asarray(Image.open(s.run/(token+'.png')))>0
            if n=='execute_grasp_attempt':held=boxes[a['preview_id']]
            if n=='place_on_support':
                put(task.slot/'source.json',dict(run=p.name,step=s.state()['steps'],forced=0))
                if mode in ('TN','TF'):s.offset=offset(s,held,a['target_id'],mode)
            motion=n in ('execute_grasp_attempt','place_on_support')
            if log and motion:
                cams={cam:sha(s.run/(s.snap+cam+'.png')) for cam in ('agentview','robot0_eye_in_hand')}
                obs=log.observe(s.snap,cams,s.state()['steps'])
                d=log.decide(obs,'replay',dict(tool=n,args=a,turn=c['i'],request_sha=sha(request)))
                x=log.begin(d,a['after_operation'])
            t=time.monotonic()
            z=task.call(s,n,a,dict(requests=[],calls=ev['calls']))
            ev['calls'].append(dict(tool=n,i=c['i'],args=a,result=z,s=time.monotonic()-t))
            if log and motion:log.finish(x,z)
            if n=='place_on_support':break
            for x,y in [(old,z),(old.get('fresh_snapshot',{}),z.get('fresh_snapshot',{}))]:
                for field in ['snapshot_id','id']:
                    if field in x:ids[x[field]]=y[field]
            if 'center_xy_m' in old:assert old['center_xy_m']==z['center_xy_m']
            for x,y in zip(old.get('preview',{}).get('options',[]),z.get('preview',{}).get('options',[]),strict=True):
                assert x['contact_m']==y['contact_m']
                ids[x['preview_id']]=y['preview_id']
                boxes[y['preview_id']]=row['geometry']['aabb_m']
    finally:
        if log:log.file.close()
        put(s.run/'events.json',ev);s.close()
if __name__=='__main__':replay(*sys.argv[1:])
