"""Read-only native service diagnosis. No simulator writer, no action tool."""
import base64
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from rua_g2.service import Native, PROFILE

p=Path(sys.argv[1])
gpu=int(sys.argv[2])
assert 0<=gpu<4
out=Path(os.environ['R04_OUTPUT'])
client=Native(262144,port=18440+gpu,thinking=gpu>=2,timeout=None)
frames=[]
for line in (p/'stream.jsonl').read_text().splitlines()[:8]:
    row=json.loads(line)
    raw=(p/'stream'/row['file']).read_bytes()
    assert row['run']==p.name and row['evidence']=='sha256:'+hashlib.sha256(raw).hexdigest()
    with np.load(BytesIO(raw),allow_pickle=False) as z:
        assert json.loads(str(z['body']))['time_s']==row['time_s']
        buf=BytesIO()
        Image.fromarray(z['rgb']).save(buf,format='PNG')
    frames.append(dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode())))
assert len(frames)==8
results=[]
mode=sys.argv[3] if len(sys.argv)>3 else 'baseline'
plans={'baseline':[(2,0),(8,32768 if gpu%2==0 else 65536),(2,0)],
       'capacity':[(8,98304)],'separator':[(8,0),(8,0)]}
for i,(n,size) in enumerate(plans[mode]):
    content=[dict(type='text',text=' x'*size+'\n只读服务测试。请只回答输入图片的张数。'),*frames[:n]]
    if mode=='separator' and i:
        content=content[:1]+[x for f in frames[:n] for x in (dict(type='text',text='图像：'),f)]
    req=dict(profile=PROFILE,model='qwen4',temperature=0,tools=[],reasoning_effort='high' if gpu>=2 else 'low',
             messages=[dict(role='user',content=content)])
    raw=json.dumps(req,ensure_ascii=False).encode()
    (out/f'{i}.wire').write_bytes(raw)
    r=client(req)
    (out/f'{i}.response').write_text(json.dumps(r))
    result={k:r.get(k) for k in ('delivery','usage','seconds','peak_bytes','attention_backend','images','error','reason',
                                 'service_terminal','generation_complete','resource_failure','accounting','bridge_request_id','client_request_id')}
    result.update(request=hashlib.sha256(raw).hexdigest(),gpu=gpu,n=n,padding=size)
    if not r.get('error'):
        assert r['images']==n and r['thinking_mode']==(gpu>=2)
        result.update(reply=r['choices'][0]['message']['content'],tokens_sha256=hashlib.sha256(json.dumps(r['token_ids']).encode()).hexdigest())
    results.append(result)
    print(json.dumps(result),flush=True)
    if r.get('error'):break
if len(results)==3:
    assert results[0]['request']==results[2]['request']
(out/'summary.json').write_text(json.dumps(results,indent=2))
