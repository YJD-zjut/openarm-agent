"""Zero-integration self-test for Monitor candidate; not independent acceptance.
Run: python simulation/r01_monitor_contact_schema_test.py /path/to/compact-evidence
"""
import ast,copy,json,sys,subprocess,types
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).parent))
import r01_d046 as candidate
from r01_reconcile import digest
BASE='c598c369f6e7f9cadaf08016148629f6e6ed1e3e'
repo=Path(__file__).resolve().parents[1]
old=types.ModuleType('frozen_baseline')
exec(compile(subprocess.check_output(['git','-C',str(repo),'show',BASE+':simulation/r01_d046.py']),'baseline r01_d046.py','exec'),old.__dict__)
root=Path(sys.argv[1]);rows=[json.loads(x) for x in (root/'r01_b7/boundary.jsonl').read_text().splitlines()]
for a in rows:old.check_row(a);candidate.check_row(a)
print('PASS all six actual B7 boundary rows accepted by old/new row validators')
for case in ['r01_contact_c','r01_contact_hold','r01_contact_release']:
 for a in map(json.loads,(root/case/'boundary.jsonl').read_text().splitlines()):candidate.check_row(a)
print('PASS actual empty, close, carry, hold, supported release boundary schemas')
for name in ['integer_false','integer_true','string','missing','extra','empty_integer']:
 a=copy.deepcopy(rows[-1]);f=a['end46']['contact_facts']
 if name=='integer_false':f['supported']=0
 if name=='integer_true':f['opposed_recent']=1
 if name=='string':f['supported']='false'
 if name=='missing':f.pop('supported')
 if name=='extra':f['extra']=False
 if name=='empty_integer':a['end46']['empty']=0
 if name in ['integer_false','integer_true','string','missing','extra','empty_integer']:old.check_row(a)
 try:candidate.check_row(a)
 except (ValueError,KeyError):print('REJECT candidate row',name)
 else:raise AssertionError(name)
# Test exact current() method in its class cell; parent body read is synthetic.
class Parent:
 def current(self):return dict(id='state',steps=10)
def klass(source):
 tree=ast.parse(source);c=next(z for z in tree.body if isinstance(z,ast.ClassDef) and z.name=='Local');method=next(z for z in c.body if isinstance(z,ast.FunctionDef) and z.name=='current')
 node=ast.ClassDef(name='Local',bases=[ast.Name(id='Session',ctx=ast.Load())],keywords=[],body=[method],decorator_list=[]);node=ast.fix_missing_locations(node)
 ns=dict(Session=Parent,json=json);exec(compile(ast.Module(body=[node],type_ignores=[]),'exact Local.current AST','exec'),ns);return ns['Local']
oldclass=klass(subprocess.check_output(['git','-C',str(repo),'show',BASE+':simulation/r01_a11.py']).decode());newclass=klass((repo/'simulation/r01_a11.py').read_text())
def current(c,facts,window=True):
 o=c();o.actor_limit=370;o.window46=window;o.arm=types.SimpleNamespace(data={'steps':np.asarray(10),'contact_facts':np.asarray(json.dumps(facts))});return o.current()
facts=rows[0]['end46']['contact_facts'];assert current(oldclass,facts)==current(newclass,facts)
for bad in [{'empty':True,'supported':1,'opposed_recent':False},{'empty':True,'supported':False},dict(facts,extra=False)]:
 current(oldclass,bad)
 try:current(newclass,bad)
 except (ValueError,KeyError):print('REJECT candidate malformed initial/read facts')
 else:raise AssertionError(bad)
# Out-of-scope old transport is not silently migrated.
assert current(oldclass,dict(facts,supported=1),False)==current(newclass,dict(facts,supported=1),False)
print('PASS non-window historical Local behavior unchanged; legacy audit format still requires explicit versioning before integration')
print('SELF-TEST ONLY: no physics/model; same-source coherent false facts remain beyond this schema fix')
