"""Attribute physical execution by actual child ID, not program intent."""
import json,sys,base64,io,tempfile
from pathlib import Path
from PIL import Image
import numpy as np
from r02_pack import restore
from r03d_visibility import audit
from r03d_program_audit import audit as programs

def review(tag):
    p=Path('r03c_data')/tag
    run=Path('runs')/json.loads(p.with_suffix('.json').read_bytes())['id']
    events=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).open()))
    seen=[]
    with tempfile.TemporaryDirectory() as tmp:
        restore(p,Path(tmp))
        for e in events:
            if e['kind']!='sample' or e['state']['steps']<=10:continue
            obs=str(e['source_index'])+'.npz'
            with np.load(run/obs) as data:rgb=data['robot0_eye_in_hand']
            for f in sorted(Path(tmp).glob('*.wire'),key=lambda x:int(x.stem)):
                if not (p/(f.stem+'.response')).exists():continue
                msgs=json.loads(f.read_bytes())['messages']
                matched=False
                for m in msgs:
                    c=m.get('content')
                    if not isinstance(c,list) or e['snapshot_id'] not in str(c[0]):continue
                    imgs=[v['image_url']['url'] for v in c if v['type']=='image_url']
                    if len(imgs)==2 and np.array_equal(np.array(Image.open(io.BytesIO(base64.b64decode(imgs[1].split(',')[1])))),rgb):
                        matched=True
                        break
                if matched:
                    seen.append(dict(first_request=int(f.stem),steps=e['state']['steps'],**audit(tag,obs,'19')))
                    break
    return dict(**programs(tag),received_views=seen)
if __name__=='__main__':print(json.dumps(review(sys.argv[1]),indent=2))
