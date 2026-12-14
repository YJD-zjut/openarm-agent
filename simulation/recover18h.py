"""Local only. Replay through first reviewed preview; fresh decisions thereafter."""
from run18f import Review,run,Replay,R,read,local
from pre18g import verify
import json,sys,hashlib

class Prefix(Replay):
    def __call__(self,d):
        if self.i>self.end:return local(d)
        return super().__call__(d)

class Branch(Review):
    checked=False
    def call(self,s,n,a,e):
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
            z['independent_visual_estimate']=self.review.copy()
            if self.mode=='HC':
                z['independent_visual_estimate']['crop_answer']=verify(s.run,oid,s.run/'crop','crop')
            if self.mode=='HS':
                z['scope']=dict(object_id=oid,applies_to='all poses of this region',geometry='options do not verify identity',remaining_requests=14-len(e['requests']))
        return z

def branch(mode,key):
    p=R/read(R/'V18f'/key/'run.json')['run']
    c=next(c for c in read(p/'events.json')['calls'] if 'independent_visual_estimate' in c['result'])
    b=Branch(mode,key)
    b.old=p;b.turn=c['i'];b.review=c['result']['independent_visual_estimate']
    assert b.review['answer']=='no'
    (b.slot/'source.json').write_text(json.dumps(dict(run=p.name,forced=b.turn+1,step=10)))
    run(key,model=Prefix(p,b.turn),experiment=b)
if __name__=='__main__':
    for k in sys.argv[1:]:
        for m in (['HC','HS'] if k in ['J2','P2'] else ['HS','HC']):branch(m,k)
