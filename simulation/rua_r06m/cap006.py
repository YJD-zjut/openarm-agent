"""Offline Monitor check of fixed source parser methods, no actor invocation."""
import ast
import hashlib
import itertools
import json
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

root = Path(os.environ['OPENARM_SIM_ROOT'])/'R05M-sources/632443ba'
out = Path(os.environ['R04_OUTPUT'])
sources = {}
ns = {'json':json}
def source(name):
    data=(root/name).read_bytes()
    sources[name]=hashlib.sha256(data).hexdigest()
    return ast.parse(data).body

def load(node):
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])), '<parser>', 'exec'),ns)

for path,fn in [('r01_a11.py','validate_batch'),('r03b_batch.py','parse'),('r03c.py','protocol')]:
    load(next(n for n in source(path) if isinstance(n,ast.FunctionDef) and n.name==fn))
mod=ModuleType('r03c')
mod.protocol=ns['protocol']
sys.modules['r03c']=mod
ns['Base']=type('Base',(),{'parse_calls':staticmethod(ns['protocol'])})
parent='Base'
for path,name in [('rua_r05/workspace.py','Session'),('rua_r05/sensors.py','SensorSession'),
                  ('rua_r05/plan_image_view.py','PlanImageMixin'),('rua_r06/read_pair.py','PlanReads')]:
    node=next(n for n in source(path) if isinstance(n,ast.ClassDef) and n.name==name)
    node.body=[n for n in node.body if isinstance(n,ast.FunctionDef) and n.name=='parse_calls']
    node.bases=[ast.Name(id=parent,ctx=ast.Load())]
    load(node)
    parent=name

def session(cls):
    s=ns[cls]()
    s.diagnostic=s.unknown=s.readonly=False
    s.defer_refresh_image=False
    s.log=SimpleNamespace(inflight=False)
    return s

a,b=session('PlanImageMixin'),session('PlanReads')
def choice(names):
    return dict(finish_reason='tool_calls',message=dict(tool_calls=[
        dict(id='id'+str(i),type='function',function=dict(name=n,arguments=json.dumps(
            {} if n=='hand_geometry' else dict(ref='p'+str(i))))) for i,n in enumerate(names)]))
def parse(s,c):
    return s.parse_calls(c,{'snapshot_id':'s'},spatial=True)
def denied(rows):
    return all(n=='invalid_batch' for _,n,_ in rows)

reads=('route_options','plan_image','hand_geometry')
writes=('move','execute_plan','follow_plan','gripper','observe','preview_move')
positive=negative=0
for refresh in (False,True):
    a.defer_refresh_image=b.defer_refresh_image=refresh
    for size in [2,3]:
        for names in itertools.product(reads,repeat=size):
            if 'route_options' not in names:continue
            packet=choice(names)
            assert denied(parse(a,packet))
            actual=parse(b,packet)
            assert actual==[(x['id'],x['function']['name'],json.loads(x['function']['arguments']))
                             for x in packet['message']['tool_calls']]
            positive+=1
            for w in writes:
                for i in range(size+1):
                    names2=names[:i]+(w,)+names[i:]
                    assert denied(parse(b,choice(names2))),names2
                    negative+=1
for s,k in [(b,'unknown'),(b,'readonly'),(b,'diagnostic'),(b.log,'inflight')]:
    setattr(s,k,True)
    assert denied(parse(b,choice(reads)))
    setattr(s,k,False)
bad=choice(reads)
bad['message']['tool_calls'][1]['id']='id0'
try:parse(b,bad)
except ValueError:pass
else:raise AssertionError('duplicate')
historical={}
if len(sys.argv)>1:
    for turn in (30,32,35,38):
        p=Path(sys.argv[1])/f'{turn}.response'
        packet=json.loads(p.read_bytes())['choices'][0]
        assert denied(parse(a,packet))
        calls=parse(b,packet)
        assert calls==[(x['id'],x['function']['name'],json.loads(x['function']['arguments']))
                       for x in packet['message']['tool_calls']]
        historical[turn]=dict(sha=hashlib.sha256(p.read_bytes()).hexdigest(),calls=calls)
result=dict(sources=sources,positive=positive,mixed_rejected=negative,state_controls=4,
            duplicate_rejected=True,historical=historical,
            scope='Isolated AST parser methods over protocol base. No actor, preview resolution, physical dispatch or runtime MRO claim.')
(out/'audit.json').write_text(json.dumps(result,indent=2))
print(positive,negative,len(historical))
