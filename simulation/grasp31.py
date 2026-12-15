"""D031 deterministic first grasp using frozen ordinal, never an oracle."""
from runhm import Higher,Raised,R,read,put,Image,np,json,sys
from viewpoint10 import MetricView,segment
import time,cv2
def main(mode,k):
    p=R/read(R/'QA18f'/k/'run.json')['run']
    orig=read(p/'events.json')['calls']
    def args(i):
        f,=read(p/f'{i}.response.json')['choices'][0]['message']['tool_calls']
        assert f['id']==orig[i]['id']
        return json.loads(f['function']['arguments'])
    a,b=args(1),args(2)
    rank=[x['preview_id'] for x in orig[1]['result']['preview']['options']].index(b['preview_id'])
    oid=orig[1]['result']['id']
    task=Higher(mode,k)
    cfg,*_=task.setup()
    s=Raised(cfg);task.sim=s
    put(task.slot/'run.json',dict(run=s.run.name))
    ev=dict(calls=[],source=p.name,ordinal=rank)
    def call(i,params):
        n=orig[i]['tool']
        z=task.call(s,n,params,dict(requests=[],calls=ev['calls']))
        ev['calls'].append(dict(tool=n,i=i,args=params,result=z))
        return z
    def locate(v,q,rect,prediction=None):
        h,w=v.valid.shape
        l,t,r,d=np.rint(np.array(rect)*[w,h,w,h]/1000).astype(int)
        roi=(int(l-7),int(t-7),int(r+7),int(d+7))
        raw=np.asarray(Image.open(p/(oid+'.png')))>0
        cv2.setRNGSeed(101)
        _,parts=segment(v,q,roi)
        ev.update(blocks=[z['pixels'] for _,z in parts],match=bool(parts and np.array_equal(parts[0][0],raw)))
        start=time.perf_counter()
        if mode=='GA':
            row=read(p/(oid+'.json'));row['source']=v.source
            return row,raw
        scores=np.load(R/('raw31' if mode in ('RB','RD') else 'text31')/(k+'.npy')) if mode!='GC' else (v.valid & (v.xyz[:,:,2]>float(s.data['surface'])+.008)).astype(float)
        if mode not in ('GB','RB'):
            j=np.zeros_like(scores);x,y,X,Y=roi;j[y:Y,x:X]=scores[y:Y,x:X];scores=j
        meta,items=segment(v,q,prediction=(scores,dict(method=mode)))
        ev.update(sizes=[z['pixels'] for _,z in items],post_s=time.perf_counter()-start)
        if not items:raise ValueError('empty_segmentation')
        mask,reg=items[0]
        if mode=='GC':meta['backend']='support-depth'
        return dict(source=v.source,query=q,segmentation=meta,region=reg,geometry=v.geometry(mask)),mask
    try:
        call(0,{})
        rev=a['snapshot_id']+a['camera']
        assert (p/(rev+'.png')).read_bytes()==(s.run/(s.snap+a['camera']+'.png')).read_bytes()
        a['snapshot_id']=s.snap
        MetricView.locate=locate
        z=call(1,a)
        options=z.get('preview',{}).get('options',[])
        if rank>=len(options):ev['stop']='no_ordinal'
        else:
            b['preview_id']=options[rank]['preview_id']
            call(2,b)
    finally:
        put(s.run/'events.json',ev);s.close()
if __name__=='__main__':main(*sys.argv[1:])
