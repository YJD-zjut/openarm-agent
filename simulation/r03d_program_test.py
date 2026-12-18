"""Replay D01 programs under the same read-only physical snapshot, no motion."""
import json, unittest, time, hashlib
from pathlib import Path
from types import SimpleNamespace as NS
import numpy as np
from r01_a11 import point
from r03c import program

def replay(root,src,i):
    frozen=json.loads((root/'files.json').read_bytes())
    raw=src/'7.npz'
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==frozen[raw.name]
    with np.load(raw) as z:data=dict(z)
    w=json.loads((root/f'{i}.wire.refs').read_bytes())
    obs=[json.loads(m['content'][0]['text']) for m in w['messages'] if isinstance(m['content'],list) and m['content'][0].get('text','').startswith('{"snapshot"')][-1]
    assert obs['body']['steps']==int(data['steps']) and obs['body']['time']==float(data['time'])
    s=NS(snapshot=obs['snapshot'],current=lambda:obs['body'],window46=True,arm=NS(data=data))
    c=json.loads((root/f'{i}.response').read_bytes())['choices'][0]['message']['tool_calls']
    assert len(c)==1 and c[0]['function']['name']=='workspace'
    a=json.loads(c[0]['function']['arguments'])
    measures={}
    def read(name,q):
        if name!='surface_point':raise ValueError(name)
        r=point(s,q)
        measures[f"{q['x']},{q['y']}"]=r['world_m']
        return r
    out=program(a['code'],{},read,time.monotonic()+10)
    if measures:assert out['result']==measures
    return out

class ProgramTest(unittest.TestCase):
    def test_limits(self):
        def invoke(code):
            return program(code,{},lambda *_:self.fail('unexpected dispatch'), time.monotonic()+5)
        self.assertEqual(invoke('result=str(4)+","+str(0)')['result'],'4,0')
        for expr in ('str(call)','str([])','str(1).__class__','str.__call__(2)','str(1,2)','str({})'):
            self.assertIn('error',invoke('result='+expr))
        self.assertIn('missing_op',invoke('result=missing_op()')['error'])
        self.assertIn('error',invoke('str=3'))
if __name__=='__main__':
    import sys
    if len(sys.argv)==2:
        print(json.dumps([replay(Path('r03c_data/D01'),Path(sys.argv[1]),i) for i in (12,14)],indent=2))
    else:unittest.main()
