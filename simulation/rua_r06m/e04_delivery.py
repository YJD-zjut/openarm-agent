"""Offline input audit. Does not call, resume, resend or infer internal model state."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import base64,io,json,os,sys
import numpy as np
from PIL import Image

out=Path(os.environ['R04_OUTPUT'])
job=out.parent/'M01-R06E04VIEW'
root=Path(sys.argv[1])
data=json.loads((job/'result.json').read_bytes())
assert root.name==data['run']=='50196b19cf954b949147f46382f3b97b'
records=json.loads((job/'records.json').read_bytes())
assert len(set(r['request_id'] for r in records))==14 and all(r['delivered'] for r in records)
for path,digest in data['sources'].items():
    assert sha256((root/path).read_bytes()).hexdigest()==digest
selected,=[r for r in data['rows'] if r['sid'].startswith('0426b9') and r['camera']=='d435']
sid=selected['sid']
sources={}
queries={}
for r in data['rows']:
    key=r['rgb_sha256']
    rgb=np.asarray(Image.open(root/(r['sid']+r['camera']+'.png')).convert('RGB'))
    assert sha256(rgb.tobytes()).hexdigest()==key
    raw=(job/r['archive']).read_bytes()
    assert sha256(raw).hexdigest()==r['sha256']
    with np.load(io.BytesIO(raw),allow_pickle=False) as z:
        union=z['labels']>0
        assert np.array_equal(union,z['probability']>=.5)
    def edge(mask):return [int(a.sum()) for a in [mask[0],mask[-1],mask[:,0],mask[:,-1]]]
    blue=rgb[:,:,2].astype(int)-rgb[:,:,:2].max(axis=2).astype(int)
    sources.setdefault(key,[]).append(r['sid'])
    queries[r['sid']+r['camera']]=dict(rgb_sha256=key,border= edge(union),
        blue_border={str(v):edge(blue>v) for v in (25,50,75)},sim_s=r['t'])
reqs=sorted(root.glob('*.request.json'),key=lambda f:int(f.name.split('.')[0]))
assert len(reqs)==97
seen={};addresses=[];offered=[];calls=Counter();inputs=[]
decodes={}
for i,path in enumerate(reqs):
    assert path.name==f'{i}.request.json'
    raw=path.read_bytes()
    req=json.loads(raw)
    if sid.encode() in raw:addresses.append(i)
    names={e['function']['name'] for e in req['tools']}
    if {'observation_window','review_snapshot'}<=names:offered.append(i)
    imagekeys=[]
    for m in req['messages']:
        if not isinstance(m['content'],list):continue
        for part in m['content']:
            if part.get('type')!='image_url':continue
            image=base64.b64decode(part['image_url']['url'].split(',',1)[1],validate=True)
            key=sha256(image).hexdigest()
            if key not in decodes:
                pixels=np.asarray(Image.open(io.BytesIO(image)).convert('RGB'))
                decodes[key]=sha256(pixels.tobytes()).hexdigest()
            imagekeys.append(decodes[key])
            seen.setdefault(decodes[key],set()).add(i)
    inputs.append(dict(index=i,sha256=sha256(raw).hexdigest(),rgb=imagekeys))
    response=root/f'{i}.response.json'
    if response.exists():
        msg=json.loads(response.read_bytes()).get('choices',[{}])[0].get('message',{})
        calls.update(c['function']['name'] for c in msg.get('tool_calls') or [])
report=dict(run=root.name,selected=sid,source_frames=queries,by_rgb={k:dict(snapshots=v,
    request_indices=sorted(seen.get(k,set()))) for k,v in sources.items()},
    snapshot_reference=addresses,offered=offered,calls=calls,request_count=len(inputs),
    full_frame_match=sorted(seen.get(selected['rgb_sha256'],set())),pixel_variants=len(seen))
(out/'result.json').write_text(json.dumps(report,indent=2))
(out/'inputs.json').write_text(json.dumps(inputs,indent=2))
print('selected',report['full_frame_match'],'tools',len(offered),'id',len(addresses),'first',min(addresses),calls)
print(queries[sid+'d435'])
