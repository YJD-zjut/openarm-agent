"""Paired candidate-only replay on the exact saved pre-motion observations."""
from contact18i import Contact
from pathlib import Path
import numpy as np,json
def read(p):return json.loads(p.read_text())
for k in ['J','J3','P3','C3']:
    p=Path('runs')/read(Path('runs/II18f')/k/'run.json')['run']
    args={c['id']:json.loads(c['function']['arguments']) for m in read(p/'history.json') for c in m.get('tool_calls',[]) if c['function']['name']=='locate_object'}
    for t in read(p/'events.json')['calls']:
        if t['tool']=='execute_grasp_attempt':break
        if t['tool']!='locate_object' or 'preview' not in t['result']:continue
        r=t['result'];a=args[t['id']];oid=r['id']
        from PIL import Image
        from types import SimpleNamespace
        row=read(p/(oid+'.json'));mask=np.array(Image.open(p/(oid+'.png')))>0
        s=object.__new__(Contact)
        s.snap=a['snapshot_id'];s.run=p;s.items={};s.carry=None;s.plans={};s.ops=0
        s.scene=SimpleNamespace(measure=lambda *args:(row,mask))
        with np.load(p/'1.npz') as f:s.data=dict(f)
        counts=[]
        for flag in [False,True]:
            s.contact_section=flag
            x=s.measure(**a);options=s.preview(x['id'])['options']
            if not flag:
                assert x['center_xy_m']==r['center_xy_m']
                assert [m['contact_m'] for m in options]==[m['contact_m'] for m in r['preview']['options']]
            counts.append(len(options))
        print(k,oid,a['query'],counts)
