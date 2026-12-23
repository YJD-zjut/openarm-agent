import json,sys,time,subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from r03c import program
from r01_a11 import point
root=Path(sys.argv[1])
w=json.loads((root/'55.wire').read_bytes())
obs=next(json.loads(m['content'][0]['text']) for m in w['messages'] if isinstance(m['content'],list))
data=None
for f in root.glob('*.npz'):
    if not f.stem.isdigit():continue
    with np.load(f) as z:
        if int(z['steps'])==obs['body']['steps'] and float(z['time'])==obs['body']['time']:
            data=dict(z);source=f;break
assert data is not None
s=SimpleNamespace(snapshot=obs['snapshot'],current=lambda:obs['body'],window46=True,arm=SimpleNamespace(data=data))
s.supports_world_delta=any(t['function']['name']=='move' and 'world_delta' in t['function']['parameters']['properties']['frame']['enum'] for t in w['tools'])
code=json.loads(json.loads((root/'55.response').read_bytes())['choices'][0]['message']['tool_calls'][0]['function']['arguments'])['code']
reports=[]
real=subprocess.Popen
for candidate in (False,True):
    reads=[]
    def dispatch(name,args):
        assert name=='surface_point'
        value=point(s,args)
        reads.append(value)
        return value
    def spawn(args,**kw):
        child=Path(__file__).resolve().parents[1]/'D135/candidate-child.py' if candidate else Path(__file__).with_name('original-child.py')
        args=[*args[:3],str(child),*args[4:]]
        return real(args,**kw)
    with patch('r03c.subprocess.Popen',spawn):
        result=program(code,{},dispatch,time.monotonic()+20,output_alias=True,limits=(2,96,10,65536))
    reports.append(dict(candidate=candidate,source=source.name,reads=reads,result=result))
print(json.dumps(reports,indent=2))
