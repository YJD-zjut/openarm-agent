"""Post-hoc read-only opportunity test, using only metadata already sent to the old client."""
import base64,io,json,os,sys
from pathlib import Path
from types import SimpleNamespace
from hashlib import sha256
from PIL import Image
from jsonschema import Draft202012Validator
from .cross_view import CrossView
from rua_perception.observation import Identity

root=Path(sys.argv[1])
out=Path(os.environ['R04_OUTPUT'])
summary=json.loads((out.parent/'I01-R06E04INPUT/result.json').read_bytes())
assert root.name==summary['run']
source_hashes={}
for f in ['rua_r04b/review.py','rua_r05m/window_pixels.py','rua_r05m/evidence.py']:
    a=Path(f).read_bytes()
    assert a==(root.parent.parent/f).read_bytes()
    source_hashes[f]=sha256(a).hexdigest()
raw=(root/'24.request.json').read_bytes()
req=json.loads(raw)
tools={f['function']['name']:f['function']['parameters'] for f in req['tools']}
receipt,=[json.loads(m['content']) for m in req['messages'] if m.get('tool_call_id')=='native_23_0']
info,=[a for a in receipt['archived_frames'] if a['camera']=='d435']
sid=info['snapshot_id']
assert sid==summary['selected'] and info['historical']
time=info['sim_s']
b=json.loads((root/(sid+'.body.json')).read_bytes())
camera=SimpleNamespace(identity=Identity(sid,sid,'d435',time,'base',info['source']),
                       rgb=Image.open(root/(sid+'d435.png')).convert('RGB'))
import numpy as np
camera.rgb=np.asarray(camera.rgb)
def body(key):
    assert key==sid
    return b
sim=SimpleNamespace(cameras_by_id={(sid,'d435'):camera},snap=None,memory=SimpleNamespace(body=body))
driver=CrossView(semantic_port=19156)
target=summary['source_frames'][sid+'d435']['rgb_sha256']
def probe(tool,args):
    Draft202012Validator(tools[tool]).validate(args)
    result=driver.call(sim,tool,args,[])
    packets=driver.images_for(sim,tool,args,result)
    assert 'error' not in result and result['action_snapshot'] is False
    pixels=[]
    for msg in packets:
        if msg['type']!='image_url':continue
        raw=base64.b64decode(msg['image_url']['url'].split(',')[1],validate=True)
        pixels.append(sha256(Image.open(io.BytesIO(raw)).convert('RGB').tobytes()).hexdigest())
    return pixels
def window(a,b):
    return probe('observation_window',dict(source_kind='snapshot',cameras=['d435'],include_images=True,start_s=a,end_s=b))
r=round(time,3)
cases=dict(by_id=probe('review_snapshot',dict(snapshot_id=sid,camera='d435')),
    original=window(time,time),rounded_singleton=window(r,r),
    rounded_upper=window(0,r),rounded_interval=window(r-.001,r+.001))
assert cases['by_id']==cases['original']==cases['rounded_interval']==[target]
assert not cases['rounded_singleton'] and not cases['rounded_upper']
result=dict(run=root.name,request_sha256=sha256(raw).hexdigest(),sources=source_hashes,reference=info,
            nominal_s=r,delta_s=time-r,cases=cases,scope='Reconstructed one archived view only; no live state, action, model or actual user query.')
(out/'result.json').write_text(json.dumps(result,indent=2))
print({k:len(v) for k,v in cases.items()},time-r)
