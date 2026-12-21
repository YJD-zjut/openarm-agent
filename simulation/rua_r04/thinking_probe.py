"""Actual service check. Echo tools are data only, no physical capabilities."""
import base64
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import monotonic_ns

from rua_g2.service import Native,PROFILE

source=Path(sys.argv[1])
image_path=next(source.glob('*d415.png'))
image=dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(image_path.read_bytes()).decode()))
TOOL=dict(type='function',function=dict(name='echo_value',description='仅回报数值的数据工具，没有机器人执行能力。',
          parameters=dict(type='object',properties=dict(x=dict(type='number')),required=['x'],additionalProperties=False)))


def one(gpu):
    root=Path(os.environ['R04_OUTPUT'])/str(gpu)
    root.mkdir()
    on=gpu>=2
    client=Native(262144,port=18440+gpu,thinking=on,timeout=1800)
    health=client.request('GET','/')
    assert health['alive'] and health['worker']['ready'] and health['worker']['thinking_mode'] is on
    wrong=Native(262144,port=18440+gpu,thinking=not on)
    base=dict(model='qwen4',profile=PROFILE,temperature=0,reasoning_effort='high' if on else 'low')
    negative=wrong(dict(base,tools=[],messages=[dict(role='user',content='仅回复OK。')]))
    (root/'wrong-mode.json').write_text(json.dumps(negative))
    assert negative.get('delivery')=='not_sent'
    cases=[('text',[],[dict(role='user',content='请仅回答 OK。')]),
           ('tool',[TOOL],[dict(role='user',content='请调用echo_value工具，令x等于7，不要仅用文字代替调用。')]),
           ('image',[],[dict(role='user',content=[dict(type='text',text='请简要描述图中可见物体的颜色和形状。无法确定的说明。'),image])])]
    report=[]
    for tag,tools,messages in cases:
        request=dict(base,tools=tools,messages=messages)
        raw=json.dumps(request).encode()
        (root/(tag+'.wire')).write_bytes(raw)
        start=monotonic_ns()
        response=client(request)
        end=monotonic_ns()
        (root/(tag+'.response')).write_text(json.dumps(response))
        message=(response.get('choices') or [{}])[0].get('message',{})
        row=dict(gpu=gpu,tag=tag,mode=on,wire=sha256(raw).hexdigest(),seconds=(end-start)/1e9,
                 thought_chars=len(message.get('reasoning_content','')),tool=message.get('tool_calls'),
                 content=message.get('content'),**{k:response.get(k) for k in ('thinking_mode','error','delivery','usage','stop')})
        print(json.dumps({k:v for k,v in row.items() if k not in ('content','tool')}),flush=True)
        report.append(row)
        if response.get('error') or response.get('delivery')!='reply_received':break
        assert response['thinking_mode'] is on
        if on:assert '</think>' in response['raw_with_special']
    return report

if __name__=='__main__':
    with ThreadPoolExecutor(4) as pool:report=list(pool.map(one,range(4)))
    (Path(os.environ['R04_OUTPUT'])/'summary.json').write_text(json.dumps(report,indent=2))
