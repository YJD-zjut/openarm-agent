"""Exercise actual deployment length and a burst. No tools or robot handle."""
import base64
from concurrent.futures import ThreadPoolExecutor
import json,os
from pathlib import Path
from time import monotonic_ns
from rua_g2.service import Native,PROFILE

OUT=Path(os.environ['R04_OUTPUT'])
LIMIT=int(os.environ.get('R04_CONTEXT_PROBE',32768))


def probe(tag,content):
    client=Native(LIMIT)
    req=dict(model='qwen4',profile=PROFILE,temperature=0,tools=[],reasoning_effort='low',
             messages=[dict(role='user',content=content)])
    (OUT/(tag+'.wire')).write_text(json.dumps(req))
    start=monotonic_ns()
    r=client(req)
    end=monotonic_ns()
    (OUT/(tag+'.response')).write_text(json.dumps(r))
    print(tag,json.dumps(dict(start_ns=start,end_ns=end,**{k:r.get(k) for k in
            ('bridge_request_id','delivery','error','seconds','prompt_tokens','available_tokens','usage',
             'peak_bytes','stop','images')})),flush=True)
    if r.get('delivery')!='reply_received':raise RuntimeError('unconfirmed')
    return r


def main(p):
    suffix='\n请仅回复 OK。'
    # Determine template overhead from this deployment rather than assuming a +18 offset.
    base=probe('short',' x'+suffix)
    if base.get('error'):raise RuntimeError('short')
    n=LIMIT-(base['prompt_tokens']-1)
    for size in (20000,n-2,n):
        r=probe(str(size),' x'*size+suffix)
        if size==n:
            if r.get('error')!='context_limit' or r['prompt_tokens']!=LIMIT:
                raise RuntimeError('boundary')
        elif r.get('error') or r.get('stop')=='length':
            raise RuntimeError('near-limit generation')
        elif size==n-2 and r['usage']['total_tokens']!=LIMIT:
            raise RuntimeError('not full')
    # Distinct requests for a single, two and four archived camera frames.
    stream=list(map(json.loads,(p/'stream.jsonl').read_text().splitlines()))
    from PIL import Image
    from io import BytesIO
    import numpy as np
    def make(pair):
        data=[dict(type='text',text='依次给出各图的可见主色，不能判断写未知。简答。')]
        for i in pair:
            row=stream[i]
            with np.load(p/'stream'/row['file']) as pkt:
                buf=BytesIO()
                Image.fromarray(pkt['rgb']).save(buf,format='PNG')
            data.append(dict(type='image_url',image_url=dict(url='data:image/png;base64,'+
                       base64.b64encode(buf.getvalue()).decode())))
        return data
    jobs=[make(indices) for indices in ([0],[2,3],[4,5,6,7])]
    with ThreadPoolExecutor(len(jobs)) as pool:
        futures=[pool.submit(probe,'burst'+str(i),data) for i,data in enumerate(jobs)]
        replies=[f.result() for f in futures]
    assert len({x['bridge_request_id'] for x in replies})==3
    assert [x['images'] for x in replies]==[1,2,4] and not any(r.get('error') for r in replies)


if __name__=='__main__':
    import sys
    main(Path(sys.argv[1]))
