"""Post hoc J3 counterfactual. Keep first observation and actor's box, not later choices."""
from contact18i import Test,run
from recover18h import R,read,Prefix,uid,put,Image,np,json

k='J3'
p=R/read(R/'II18f'/k/'run.json')['run']
first=read(p/'events.json')['calls'][1]
assert first['tool']=='locate_object' and first['i']==1
oid=first['result']['id']
class Matched(Test):
    def call(self,s,n,a,e):
        if len(e['requests'])!=2 or n!='locate_object':return super().call(s,n,a,e)
        row=read(p/(oid+'.json'));src=row['source']
        rev=s.snap+a['camera']
        if (p/(src['revision']+'.png')).read_bytes()!=(s.run/(rev+'.png')).read_bytes():
            raise RuntimeError('image drift')
        token=uid();src.update(snapshot_id=s.snap,revision=rev)
        row['id']=token
        (s.run/(token+'.png')).write_bytes((p/(oid+'.png')).read_bytes())
        put(s.run/(token+'.json'),row)
        s.scene.cache[rev,a['query'],tuple(a['box'])]=row,np.asarray(Image.open(s.run/(token+'.png')))>0
        z=super().call(s,n,a,e)
        if z['center_xy_m']!=first['result']['center_xy_m']:raise RuntimeError('geometry drift')
        return z
if __name__=='__main__':
    t=Matched('IX',k)
    t.system=read(p/'0.request.json')['messages'][0]['content']
    put(t.slot/'source.json',dict(run=p.name,step=10,forced=2))
    run(k,model=Prefix(p,1),experiment=t)
    assert read(t.sim.run/'events.json')['calls'][1]['result']['center_xy_m']==first['result']['center_xy_m']
