"""Post hoc next-decision interventions. No tool execution. Original first preview only."""
from live35 import *
from pathlib import Path
from harness01.preview35 import digest
from types import SimpleNamespace
import numpy as np,io
def read(p):return json.loads(p.read_text())
def probe(m,k,offset):
 root=Path('runs')
 d=root/read(root/(m+'18f')/k/'run.json')['run']
 log=list(map(json.loads,open(d/(d.name+'.jsonl'))))
 first=next(x for x in log if x['kind']=='card')
 i=next(x['turn'] for x in log if x['kind']=='presented')
 key=first['preview']
 cam=first['cam'];meta=first['meta']
 raw=read(d/f'{i}.visible.json')
 data=dict(np.load(d/'1.npz'))
 assert digest(data[cam])==meta['raw']
 s=SimpleNamespace(run=d,data=data,plans={key:(np.array(meta['center']),np.array(meta['quaternion']),None)})
 modes=['CA','CR','CC','CG','CP']
 for mode in modes[offset:]+modes[:offset]:
    folder=Path('../../fork')/(m+k)/mode;folder.mkdir(parents=True)
    obj=copy.deepcopy(raw)
    msg=obj['messages'].pop()
    assert msg['role']=='user' and len(msg['content'])==3
    images,new=render(s,cam,first['object_id'],key,mode)
    assert new==dict(meta,mode=mode)
    for n,img in enumerate(images):
        f=io.BytesIO();Image.fromarray(img).save(f,format='PNG')
        u='data:image/png;base64,'+base64.b64encode(f.getvalue()).decode()
        if mode==m:assert u==msg['content'][1+n]['image_url']['url']
        msg['content'][1+n]['image_url']['url']=u
    if mode!='CA':obj['messages'].append(msg)
    out=invoke(obj,folder,local)
    put(folder/'output.json',out)
    c=out['choices'][0]['message'].get('tool_calls') or []
    print(m+k,mode,read(d/f'{i}.refs.json')[key],[z['function'] for z in c],flush=True)
for j,(m,k) in enumerate([('CP','U3'),('CG','U3'),('CP','K3'),('CG','J7')]):probe(m,k,j)
