"""Check the Scientist's pinned optional overlay, including the delivered scale."""
from contextlib import chdir
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
import numpy as np
from PIL import Image

from .panda_region import subset, sha, save, one, ROOT, OUT
from .check_coverage import accepted_size
from rua_r07bm.joint import git, stage


def main():
    pin=sys.argv[1] if len(sys.argv)>1 else 'd56d74b4'
    assert pin in {'d56d74b4','81de53a1'}
    version=git('rev-parse',pin).decode().strip()
    body=git('show',version+':simulation/rua_r07cm/gallery.py')
    api=ModuleType('scientist_labels')
    exec(compile(body,'pinned gallery','exec'),api.__dict__)
    run,raw,manifest,reg,ev,_=subset('R07S210','de06d4ae')
    src=one(ev['gallery_prepared'])
    plain=dict(overview='agentview')
    read=lambda b:np.asarray(Image.open(BytesIO(b)))
    with TemporaryDirectory() as d,chdir(ROOT/'R01/a0'):
        work=Path(d)
        stage(work)
        from rua_r05.sensors import SensorSession
        root=work/run
        root.mkdir()
        for k,v in raw.items():
            if k.startswith('r05-frame-'):
                (root/k).write_bytes(v)
        options=[]
        with patch.object(api,'monotonic_ns',return_value=src['ready_ns']):
            for arg in [plain,dict(plain,step_labels=False),dict(plain,step_labels=True),
                        dict(plain,step_labels='false')]:
                options.append(api.frames(root,arg,native=True))
            class Test(api.HistoryGallery,SensorSession):
                def event(self,*args,**kw):
                    pass
            s=object.__new__(Test)
            s.arm=SimpleNamespace(run=root)
            s.seen=set()
            s.source='test'
            solo=s.actor('solo','sensor_history',dict(step_labels=True))
            string=s.actor('string','sensor_history',dict(plain,step_labels='false'))
        before,negative,positive,mistyped=options
        assert before==negative and before[0]==src['grid']
        assert positive[0]['steps']==before[0]['steps'] and positive[0]['tile_wh']==before[0]['tile_wh']
        assert [s['evidence'] for s in positive[1]]==[s['evidence'] for s in before[1]]
        assert before[2]!=positive[2] and accepted_size(positive[2])
        for title,r in (('original',before),('labels',positive)):
            (OUT/(title+'.png')).write_bytes(r[2])
        a,b=map(lambda q:read(q[2]),(before,positive))
        keys=before[0]['steps']
        w,h=before[0]['tile_wh']
        cols=before[0]['columns']
        changes={}
        for i,n in enumerate(keys):
            v,u=divmod(i,cols)
            sl=np.s_[v*h:(v+1)*h,u*w:(u+1)*w]
            y,x=np.where((a[sl]!=b[sl]).any(2))
            assert len(y)
            changes[n]=dict(pixels=len(y),xyxy=list(map(int,[x.min(),y.min(),x.max(),y.max()])))
        # Same geometry, deliberately neutral images. Show which labelling
        # marks survive the actual downsampling. Not a model-readability test.
        def render(labels,red,steps):
            def load(k):
                rgb=np.full((384,384,3),245,dtype='uint8')
                if red and k==steps[0]:
                    rgb[3:17,6:40]=[250,10,10]
                return rgb,{}
            return read(api.sheet(steps,load,native=True,labels=labels)[2])
        base=render(True,False,keys)
        altered=render(True,True,keys)
        assert np.array_equal(base,altered)
        assert not np.array_equal(render(False,False,keys),render(False,True,keys))
        indices=np.where((base[:h,:w]!=245).any(2))
        ys=sorted(set(map(int,indices[0])))
        first=render(True,False,keys[:13])
        rect=np.where((first[:96,:96]!=245).any(2))
        ys4=sorted(set(map(int,rect[0])))
        # Region occupied by the new step label, including background.
        # The archived projection centre is only used for this post-exit audit.
        import json
        seen=json.loads((OUT.parent/'I01-R07CX7/R07S210.json').read_bytes())
        centers=seen['reads'][-1]['gallery']['pixels']
        changed_centers=[]
        for sample in centers:
            x,y=sample['pixel_xy']
            if np.any(a[y-1:y+2,x-1:x+2]!=b[y-1:y+2,x-1:x+2]):
                changed_centers.append(sample['step'])
        print('center changes in steady case',changed_centers,'of',len(centers),flush=True)
        print('source pin',version,'native tiles',len(keys),w,'changed',changes[keys[0]],
              'glyph rows on flat 5,4 cols',ys,ys4,'top corner loss',flush=True)
        print('step_labels alone',solo,'string false switched overlay',positive==mistyped,flush=True)
        save('labels.json',dict(scientist=version,source=sha(body),archive=manifest,
             omitted=before[0],explicit_false_same=negative==before,explicit_true=positive[0],
             same_order_and_native_evidence=True,changed_cells=changes,central_differences=changed_centers,
             flat_probe_non_background_rows=dict(five=ys,four=ys4),
             examples_identical_only_with_overlay=True,alone=solo,mistyped=string,
             actor_string_false_enabled=string.get('image_sha256')==positive[0]['image_sha256'],
             limit='Actor-level invalid input, not a claim that the provider will generate it. No VLM.'))


if __name__=='__main__':
    main()
