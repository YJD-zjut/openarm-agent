"""Exploratory after inspecting training predictions. Matched query at two times.
No new physical outcomes. Fail closed on an unexecuted test side.
"""
from pilot17 import D, T, read, pair, local, log
from pathlib import Path
import json, time, base64
def rows(name): return list(map(json.loads,(D/(name+".jsonl")).read_text().splitlines()))
def main():
    out=D/'matched'
    out.mkdir()
    bags={'before':[], 'after':[]}
    for p in rows('physical'):
        i=p['scene']
        if i>=1708 or p['result']!='lift_motion':continue
        f=Path('runs/cross14')/str(i)
        side='LR'.index(p['choice'])
        feat=pair(f)[side]
        for v in (['before','after'] if i%2 else ['after','before']):
            img=f/'close.png' if v=='before' else Path('runs')/p['run']/'terminal17.png'
            b=base64.b64encode(img.read_bytes()).decode()
            part=[dict(type='image_url',image_url=dict(url='data:image/png;base64,'+b)),
                  dict(type='text',text='Which can is on the '+['left','right'][side]+' side of the image? Reply A for alphabet soup, B for tomato sauce, U if neither or unsure. Exactly one letter.')]
            req=dict(model='qwen4',messages=[dict(role='user',content=part)],temperature=0,reasoning_effort='none',max_tokens=16)
            st=time.monotonic()
            raw=local(req)
            (out/f'{i}{v}.json').write_text(json.dumps(dict(request=req,response=raw,wall=time.monotonic()-st)))
            a=raw['choices'][0]['message']['content'].strip()
            if a in ('A','B') and feat is not None:
                bags[v].append(dict(i=i,label=T['AB'.index(a)],feature=feat.tolist()))
    (out/'writes.json').write_text(json.dumps(bags))
    choices={}
    for d in rows('decisions'):
        i=d['i']
        if i<1708:continue
        x=pair(Path('runs/cross14')/str(i))
        choices[i]={k:read(bag,x,d['t'],d['a']['far'])[0] for k,bag in bags.items()}
    (out/'choices.json').write_text(json.dumps(choices))
if __name__=='__main__':main()
