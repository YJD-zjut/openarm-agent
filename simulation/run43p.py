"""Fixed action replay in a fresh LIBERO worker per candidate. No model or truth routing."""
from inspect43 import *
from trial11 import PandaTask
from time import monotonic
import sys
def execute(v,kind,j):
    start=monotonic();d=Path('runs')/v['run'];cfg=read(d/'config.json')
    s=Joined(cfg)
    try:
        s.observe()
        with np.load(d/'1.npz') as src:
            for key in ('eef','jaw','quat','agentview','agentview_z','agentview_T','agentview_K','robot0_eye_in_hand','robot0_eye_in_hand_z'):
                assert np.array_equal(s.data[key],src[key]),key
        cam=v['camera'];c=next(z for z in read(d/'events.json')['calls'] if z['tool']=='locate_object')['result']
        row=read(d/(c['id']+'.json'));mask=np.array(Image.open(d/(c['id']+'.png')))>0
        assert hashlib.sha256(mask.tobytes()).hexdigest()==v['mask']
        rev=s.snap+cam;row['source'].update(snapshot_id=s.snap,revision=rev)
        s.scene.cache[rev,v['query'],tuple(v['box'])]=row,mask
        original=bridge11.sections
        def section(*a,**kw):
            x,z,choices=original(*a,**kw)
            return x,z,[] if kind=='deep' and not kw else choices
        if kind=="axis":
            from axis43 import orthogonal
            section=orthogonal(original,s,[])
        with patch.object(bridge11,'sections',section):s.measure(cam,v['query'],v['box'],s.snap)
        z=s.preview(row['id'])['options'][j]
        assert v[kind][j]=={k:w for k,w in z.items() if k!='preview_id'}
        task=SimpleNamespace(receipts={})
        result=PandaTask.call(task,s,'execute_grasp_attempt',dict(preview_id=z['preview_id'],after_operation=0),{})
    finally:s.close()
    assert s.p.returncode==0
    return dict(src=v['run'],key=v['key'],mode=v['mode'],kind=kind,j=j,run=s.run.name,op=z,result=result,wall=monotonic()-start)
if __name__=='__main__':
 for v in rows(out/'release/plans.jsonl'):
    for kind in ('base','deep','axis'):
        for j in range(len(v[kind])):
            tag=v['mode']+v['key']+kind+str(j)
            if sys.argv[1:] and kind!=sys.argv[1]:continue
            p=out/(tag+'.json')
            if p.exists():continue
            record=execute(v,kind,j)
            with p.open('x') as f:json.dump(record,f)
            print(tag,record['result']['status'],flush=True)
