"""Compare archived RGB with a same-state re-render, without simulating."""
from pathlib import Path
import json
import sys
import numpy as np
from PIL import Image
from rua_perception.observation import Observation, Identity
from rua_perception.state import SelfWorld

root = Path(sys.argv[1])
run = root/'DM-feedback-HgVWYdO3/runs/6edfe6c5438e4e8898a0928355d3387b'
sid = '44d650bd85824e0b94387720ecefe8bb'
body = json.loads((run/f'{sid}.body.json').read_text())['measurement']
frames = json.loads((run/f'{sid}.json').read_text())['frames']
world = SelfWorld()
world.record_body(body)
result = {}
for cam in ('d415','d435'):
    prefix = root/'DM-resolution-469357b6f36a'/f'44-{cam}-1'
    old = run/(sid+cam)
    a,b = [np.asarray(Image.open(p.with_suffix('.png')).convert('RGB'),int) for p in (old,prefix)]
    z = np.load(old.with_suffix('.npy'))
    frame = frames[cam]
    with np.load(prefix.with_suffix('.npz')) as f:
        np.testing.assert_array_equal(z,f['z'])
        np.testing.assert_allclose(frame['T_base_optical'],f['T'])
        identity = Identity(sid,sid,cam,frame['sim_time'],'base','S04 archived RGB-D, replay K')
        obs = Observation(identity,a.astype('uint8'),z,f['K'],f['T'],body)
    world.attach(obs)
    def mask(img):
        r,g,b = img.transpose(2,0,1)
        return (r>45)&(r>1.8*g)&(r>1.8*b)&obs.view.valid
    m = mask(a)
    row = result[cam] = dict(equal=float((a==b).mean()),swapped=float((a==b[:,:,::-1]).mean()),
        max_delta=int(abs(a-b).max()),red_changed=int((m!=mask(b)).sum()),depth_equal=True)
    try:
        row['region'] = world.record_region('red-pixels-'+cam,sid,cam,m)['measurement']
    except ValueError as e:
        if str(e)!='no_valid_depth':
            raise
        row['region']=str(e)
print(json.dumps(result,indent=2))
