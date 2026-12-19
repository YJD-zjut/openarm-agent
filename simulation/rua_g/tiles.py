"""Inspect actual received tiles. Does not reconstruct missing 768px packets."""
import base64,hashlib,io,json,re
from pathlib import Path
from PIL import Image

if not __debug__:raise RuntimeError('enable assertions')
d=Path('r03c_data/GS01')
manifest=json.loads((d/'files.json').read_bytes())
def raw(name):
    if name.endswith('.wire'):
        b=re.sub(rb'@R02PNG([0-9a-f]{64})@',lambda m:(d.parent/(m[1].decode()+'.b64')).read_bytes(),(d/(name+'.refs')).read_bytes())
    else:b=(d/name).read_bytes()
    assert hashlib.sha256(b).hexdigest()==manifest[name]
    return b

events=list(map(json.loads,raw(next(d.glob('?'*32+'.jsonl')).name).splitlines()))
check=json.loads((d.parent/'GS01-roi.json').read_bytes())
seen=set()
for i,e in enumerate(events):
    if e['kind']!='receipt' or 'origin_native' not in e['result']:continue
    cid=e['call_id']
    r=e['result']
    intent,=[z['intent'] for z in events[:i] if z['kind']=='decision' and z['intent']['call_id']==cid]
    assert intent['name']=='detail'
    a=intent['args']
    assert a['camera']==r['camera'] and a['snapshot_id']==r['source_snapshot']
    center=[min(576,max(192,2*a[k])) for k in ('x','y')]
    assert r['center_surface']['native_pixel']==center and [x-192 for x in center]==r['origin_native']
    delivery=next(z for z in events[i+1:] if z['kind']=='delivery' and z['accepted_response'])
    assert cid in delivery['receipt_ids']
    turn=next(z['turn'] for z in events if z['kind']=='preflight' and z['wire']==delivery['wire'])
    assert manifest[f'{turn}.wire']==delivery['wire']
    w=json.loads(raw(f'{turn}.wire'))
    label='Detail receipt '+cid+' snapshot '+a['snapshot_id']
    item,=[m['content'][j+1] for m in w['messages'] if isinstance(m['content'],list)
           for j,t in enumerate(m['content']) if t.get('text')==label]
    png=base64.b64decode(item['image_url']['url'].split(',')[1],validate=True)
    with Image.open(io.BytesIO(png)) as im:
        assert im.size==(384,384) and im.format=='PNG'
        im.verify()
    h=hashlib.sha256(png).hexdigest()
    claim,=[x for x in check if x['call']==cid]
    assert claim['delivery']==[dict(turn=turn,bound=True,png=h)] and claim['center']==r['center_surface']
    assert h not in seen
    seen.add(h)
    print(turn,r['sim_s'],r['camera'],[2*a[k] for k in ('x','y')],center,h)
assert len(seen)==3
