"""Independent readback of Monitor 589eb412 M06-REVIEW (unpack five archives together)."""
from pathlib import Path
import json,numpy as np,base64,io
from PIL import Image
def read(p):return json.loads(Path(p).read_bytes())
base=None
for n in range(1,6):
    job=read(f'M05-R06REV{n}/result.json')
    r=Path('runs')/job['run']
    d,=(r/'motion-reviews').iterdir()
    a,b=read(d/'review.json'),read(d/'return.json')
    assert b['confirmed'] and a['authorization'] is None and not read(d/'request.json')['tools']
    assert a['capture_ns']<=a['publication_ns']<=a['send_ns']<=a['reply_ns']<=a['ready_ns']
    streams=list(map(json.loads,(r/'stream.jsonl').read_bytes().splitlines()))
    src,=[x for x in streams if x['captured_ns']==a['capture_ns'] and x['camera']=='d415']
    assert src['published_ns']==a['publication_ns'] and src['time_s']==a['sample_s']
    img,=(r/'stream').glob('*.npz')
    assert src['state_id'] in img.name
    url=read(d/"request.json")["messages"][-1]["content"][-1]["image_url"]["url"]
    assert url.startswith("data:image/png;base64,")
    with np.load(img) as frame, Image.open(io.BytesIO(base64.b64decode(url.split(",",1)[1]))) as sent:
        assert np.array_equal(frame["rgb"],np.asarray(sent)) and int(frame["capture_ns"].item())==a["capture_ns"]
    pix=json.loads(a['text'])
    ops=read(r/'operations.json')
    w=read(r/'window.json')
    t=w['T0'][0]['t']
    assert t==b['returned_s'] and ops[0]['attempt_id']==b['attempt']
    data=np.load(r/'physics.npz');j=read(r/'layout.json')['block0']
    k=np.searchsorted(data['time'],t,side='right')
    prefix=[data[f][:k].tobytes() for f in ('time','qpos','qvel','ctrl')]+[read(r/'contacts.json')[:k],w['T0'][0]['qpos']]
    if base is None:base=prefix
    assert prefix==base
    y=lambda x: x['qpos'][j+1]
    print(n,k,round(a['sample_s'],3),[pix[c+' cube']['pixels'] for c in ('blue','red')],
          round((b['returned_ns']-a['ready_ns'])/1e9,4),
          sum(a['ready_ns']<x['captured_ns']<b['returned_ns'] for x in streams),
          ops[1]['intent']['translation_m'][1] if len(ops)>1 else None,
          round((y(w['T1'])-y(w['T0'][0]))*1000,4),
          round((min(data['qpos'][k:,j+2])-data['qpos'][0,j+2])*1000,4))
