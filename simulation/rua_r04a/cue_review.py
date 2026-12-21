"""Read only delivered RGB and join source time, authorization and actual motion."""
import sys,json,base64,hashlib,io
from pathlib import Path
from PIL import Image
import numpy as np
from rua_r04a.panda_files import archive

def load(p):
    return json.loads(p.read_bytes())
root=Path(sys.argv[1])
shots={}
for i in range(131,137):
    p=root/f'R04S{i}'
    files,n,wire,data=archive(p)
    log=list(map(json.loads,next(p.glob('????????????????????????????????.jsonl')).read_bytes().splitlines()))
    consume,=[r for r in log if r['kind']=='watch_consume']
    states=data('a11.jsonl')
    ends=[r for r in states if r['terminal']]
    attempts=[]
    for k in range(1,n+1):
        w=wire(k)
        c=load(p/f'candidate-{k}.json')
        assert c['wire']==files[f'{k}.wire'] and c['response_sha']==files[f'{k}.response']
        source=c['source']
        assert c['ready_ns']<=consume['ns'] and source['received_ns']<=c['send_ns']<=c['response_ns']
        if k>1:
            assert source['step']==81 and source['evidence']=='sha256:'+files['frame-81.npz']
            assert source['capture_ns']<=source['received_ns']
        msg=w['messages'][-1]['content']
        views=[base64.b64decode(z['image_url']['url'].split(',')[1]) for z in msg if z['type']=='image_url']
        assert len(views)==2
        if (i,source['step']) in shots:assert shots[i,source['step']]==views
        shots[i,source['step']]=views
        call,=load(p/f'{k}.response')['choices'][0]['message']['tool_calls']
        assert c['call']==[call['id'],call['function']['name'],json.loads(call['function']['arguments'])]
        attempts.append(c['call'][1:])
    assert consume['review']['disposition']=='shift'
    def at(step):
        return next(r for r in ends if abs(r['time']-.05*step)<1e-7)
    start=at(consume['step'])
    last=ends[-1]
    for r in [start,last]:
        f={g for g,b,ok in r['fingers'] if ok and b==19}
        assert f&{14,15} and f&{16,17} and not r['objects']['19']['links']
    dx=1000*(last['objects']['19']['xyz'][0]-start['objects']['19']['xyz'][0])
    print(i,consume['mode'],attempts,consume['step'],dx)
for step in [10,81]:
    for i in range(131,137):
        diff=[]
        for ref,img in zip(shots[135,step],shots[i,step],strict=True):
            rgb=lambda x:np.asarray(Image.open(io.BytesIO(x)).convert('RGB'))
            a,b=rgb(ref),rgb(img)
            m=np.any(a!=b,axis=2)
            diff.append([int(m.sum()),np.median(a[m],axis=0).tolist(),np.median(b[m],axis=0).tolist()] if m.any() else 0)
        print(step,i,'vs135',diff)
