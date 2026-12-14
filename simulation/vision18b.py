from pathlib import Path
import json,base64,io,random,time,itertools
from PIL import Image,ImageDraw
import numpy as np
from agent import local
R=Path('runs')
def read(p):return json.loads(p.read_text())
def folder(i):return R/read(R/'V18'/('D'+str(i))/'run.json')['run']
def first(i):
    return json.loads(read(folder(i)/'1.response.json')['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
def render(i,j,m):
    im=Image.fromarray(np.load(folder(i)/'1.npz')['agentview'])
    x,y,u,v=np.rint(np.array(first(j)['box'])*im.width/1000).astype(int)
    ImageDraw.Draw(im).rectangle((x-2,y-2,u+2,v+2),outline='magenta',width=2)
    if m=='C':
        a,b=(x+u)//2,(y+v)//2
        im=im.crop((a-40,b-40,a+40,b+40)).resize(im.size,Image.Resampling.BICUBIC)
    buf=io.BytesIO();im.save(buf,format='PNG')
    return base64.b64encode(buf.getvalue()).decode()
if __name__=='__main__':
    dst=R/'vision18b';dst.mkdir()
    jobs=list(itertools.product([4,15,28,41],[15,28,41],['butter','chocolate pudding'],'WC'))
    random.Random(1802).shuffle(jobs)
    for k,(i,j,q,m) in enumerate(jobs):
        msg=[dict(type='text',text=f'Is the main object inside the magenta rectangle {q}? Answer exactly yes, no, or unknown if uncertain.'),dict(type='image_url',image_url=dict(url='data:image/png;base64,'+render(i,j,m)))]
        req=dict(model='qwen4',temperature=0,reasoning_effort='none',max_tokens=32,messages=[dict(role='user',content=msg)])
        (dst/f'{k}.request.json').write_text(json.dumps(req))
        st=time.monotonic();out=local(req);sec=time.monotonic()-st
        (dst/f'{k}.response.json').write_text(json.dumps(out))
        with (dst/'index.jsonl').open('a') as f:print(json.dumps(dict(k=k,i=i,j=j,q=q,m=m,sec=sec)),file=f)
