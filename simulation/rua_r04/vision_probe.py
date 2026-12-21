"""Read-only inference check on archived original RGB-D images; no simulator writer."""
import base64
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from time import monotonic_ns

import numpy as np
from PIL import Image
from rua_g2.service import Native,PROFILE

source=Path(sys.argv[1])
rows=list(map(json.loads,(source/'stream.jsonl').read_bytes().splitlines()))
samples=[]
for i in (0,1,6,7):
    row=rows[i]
    raw=(source/'stream'/row['file']).read_bytes()
    assert 'sha256:'+sha256(raw).hexdigest()==row['evidence']
    with np.load(BytesIO(raw)) as pkt:
        rgb=pkt['rgb']
        buf=BytesIO()
        Image.fromarray(rgb).save(buf,format='PNG')
    samples.append(dict(type='image_url',image_url=dict(url='data:image/png;base64,'+
                                                        base64.b64encode(buf.getvalue()).decode())))

def run(gpu):
    out=Path(os.environ['R04_OUTPUT'])/str(gpu)
    out.mkdir()
    client=Native(262144,port=18440+gpu,timeout=900)
    results=[]
    for n in (1,2,4):
        content=[dict(type='text',text='这是已归档OpenArm仿真原图。按每幅图顺序描述可见物体颜色与形状，'
                     '说明遮挡或不确定的部分。只读描述，不调用机器人。'),*samples[:n]]
        request=dict(model='qwen4',profile=PROFILE,temperature=0,tools=[],reasoning_effort='low',
                     messages=[dict(role='user',content=content)])
        raw=json.dumps(request).encode()
        (out/(str(n)+'.wire')).write_bytes(raw)
        start=monotonic_ns()
        response=client(request)
        end=monotonic_ns()
        (out/(str(n)+'.response')).write_text(json.dumps(response))
        r=dict(gpu=gpu,images=n,wire=sha256(raw).hexdigest(),duration_s=(end-start)/1e9,
               **{k:response.get(k) for k in ('error','delivery','usage','seconds','peak_bytes','attention_backend','bridge_request_id')})
        results.append(r)
        print(json.dumps(r),flush=True)
        if response.get('error') or response.get('delivery')!='reply_received':break
        assert response['images']==n
    return results

if __name__=='__main__':
    out=Path(os.environ['R04_OUTPUT'])
    (out/'sources.json').write_text(json.dumps(dict(run=source.name,frames=[rows[i] for i in (0,1,6,7)]),indent=2))
    with ThreadPoolExecutor(4) as pool:results=list(pool.map(run,range(4)))
    (out/'summary.json').write_text(json.dumps(results,indent=2))
