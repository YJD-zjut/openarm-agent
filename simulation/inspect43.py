"""D043-D offline generation. Historical actor inputs only, no physics labels."""
from branch38 import Joined,read,Path,patch,bridge11
from PIL import Image
from types import SimpleNamespace
import numpy as np,json,hashlib
out=Path('../../d43p')
def rows(p):return list(map(json.loads,p.read_text().splitlines()))
def inspect(mode,k):
 d=Path('runs')/read(Path('runs')/(mode+'18f')/k/'run.json')['run']
 ledger=rows(d/(d.name+'.jsonl'))
 args=next(v['args'] for v in ledger if v['kind']=='proposal' and v['tool']=='locate_object')
 c=next(v for v in read(d/'events.json')['calls'] if v['tool']=='locate_object')['result']
 old=read(d/(c['id']+'.json'));mask=np.array(Image.open(d/(c['id']+'.png')))>0
 s=Joined.__new__(Joined);s.data=dict(np.load(d/'1.npz'));s.items={};s.plans={};s.carry=None;s.ops=0;s.run=d;s.snap=args['snapshot_id']
 assert s.snap==old['source']['snapshot_id'] and args['camera']==old['source']['camera']
 info=dict(mode=mode,key=k,run=d.name,query=args['query'],camera=args['camera'],box=args['box'],pixels=int(mask.sum()),components=old['segmentation']['instances'],mask=hashlib.sha256(mask.tobytes()).hexdigest())
 def measure(view,q,b,folder):
    kept=view.inliers(mask)[0]
    info['kept']=int(kept.sum())
    assert np.array_equal(view.source['T_base_camera'],old['source']['T_base_camera'])
    return old,mask
 s.scene=SimpleNamespace(measure=measure)
 def options():
    s.measure(**args)
    v=s.preview(c['id'])
    return [{k:w for k,w in z.items() if k!='preview_id'} for z in v['options']]
 base=options()
 assert base==[{k:w for k,w in z.items() if k!='preview_id'} for z in c['preview']['options']]
 assert next(z['preview'] for z in ledger if z['kind']=='commit_check')==c['preview']['options'][0]['preview_id']
 original=bridge11.sections
 def expand(*a,**kw):
    xy,z,sec=original(*a,**kw)
    if not kw:
        info['ordinary']=len(sec)
        return xy,z,[]
    info['deep_raw']=len(sec);info['band']=kw['band_depth']
    return xy,z,sec
 with patch.object(bridge11,'sections',expand):deep=options()
 from axis43 import orthogonal
 info['axis_test']=[]
 with patch.object(bridge11,'sections',orthogonal(original,s,info['axis_test'])):axis=options()
 info.update(base=base,deep=deep,axis=axis)
 return info
if __name__=='__main__':
 for m,k in [('YA',s+str(n)) for n in range(41,45) for s in 'KB']+[('FI','K3'),('CG','K3')]:
    info=inspect(m,k);print(json.dumps(info),flush=True)
