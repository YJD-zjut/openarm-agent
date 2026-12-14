"""Local only. Replay through first reviewed preview; fresh decisions thereafter."""
from run18f import Review,run,Replay,R,read,local
from pre18g import verify
import json,sys,hashlib
from PIL import Image
import numpy as np
from unified10 import uid,put

class Prefix(Replay):
    def __call__(self,d):
        if self.i>self.end:return local(d)
        return super().__call__(d)

class Branch(Review):
    checked=False
    def call(self,s,n,a,e):
        if n=='locate_object' and not self.checked:
            c=self.before.pop(0)
            assert c['camera']==a['camera'] and c['box']==a['box'] and c['query']==a['query']
            if c['oid']:
                row=read(self.old/(c['oid']+'.json'))
                src=row['source']
                rev=s.snap+a['camera']
                assert (s.run/(rev+'.png')).read_bytes()==(self.old/(src['revision']+'.png')).read_bytes()
                mask=(self.old/(c['oid']+'.png')).read_bytes()
                token=uid()
                src.update(snapshot_id=s.snap,revision=rev)
                row['id']=token
                (s.run/(token+'.png')).write_bytes(mask)
                put(s.run/(token+'.json'),row)
                s.scene.cache[rev,a['query'],tuple(a['box'])]=row,np.asarray(Image.open(s.run/(token+'.png')))>0
        z=super().call(s,n,a,e)
        if n=='prepare_grasp_preview' and z.get('options') and not self.checked:
            self.checked=True
            oid=a['object_id']
            def sig(p,obj):
                r=read(p/(obj+'.json'))
                return [r['query']]+[hashlib.sha256((p/(name+'.png')).read_bytes()).hexdigest() for name in (obj,r['source']['revision'])]
            old=read(self.old/'identity.response.json')['oid']
            assert sig(s.run,oid)==sig(self.old,old)
            assert len(e['requests'])==self.turn+1
            assert [u['contact_m'] for u in z['options']]==self.contacts
            z['independent_visual_estimate']=self.review.copy()
            if self.mode=='HC':
                z['independent_visual_estimate']['crop_answer']=verify(s.run,oid,s.run/'crop','crop')
            if self.mode=='HA':
                from alternative18h import alternative
                z['alternative_from_other_camera']=alternative(s,oid,self.text)
            if self.mode=='HS':
                z['scope']=dict(object_id=oid,applies_to='all poses of this region',geometry='options do not verify identity',remaining_requests=14-len(e['requests']))
        return z

def branch(mode,key):
    p=R/read(R/'V18f'/key/'run.json')['run']
    c=next(c for c in read(p/'events.json')['calls'] if 'independent_visual_estimate' in c['result'])
    b=Branch(mode+'R',key)
    b.mode=mode
    args={z['id']:json.loads(z['function']['arguments']) for m in read(p/'history.json') for z in m.get('tool_calls',[])}
    b.before=[dict(args[x['id']],oid=x['result'].get('id')) for x in read(p/'events.json')['calls'] if x['i']<=c['i'] and x['tool']=='locate_object']
    b.contacts=[u['contact_m'] for u in c['result']['options']]
    b.old=p;b.turn=c['i'];b.review=c['result']['independent_visual_estimate']
    assert b.review['answer']=='no'
    (b.slot/'source.json').write_text(json.dumps(dict(run=p.name,forced=b.turn+1,step=10)))
    run(key,model=Prefix(p,b.turn),experiment=b)
    assert any('independent_visual_estimate' in x['result'] for x in read(b.sim.run/'events.json')['calls'])
if __name__=='__main__':
    for k in sys.argv[1:]:
        for m in (['HC','HS'] if k in ['J2','P2'] else ['HS','HC']):branch(m,k)
