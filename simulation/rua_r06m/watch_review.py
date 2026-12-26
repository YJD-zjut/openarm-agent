"""S04 component counterexamples. No simulator, model or control writes.
Use fixed source fragments for worker require/selection/clock paths only.
Original function bodies are not patched. Test harness supplies external state.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace as NS

import numpy as np

out=Path(os.environ['R04_OUTPUT'])
ref=sys.argv[1]
source=out.parents[1]/'R05M-sources'/ref[:8]/'simulation'
blobs={}
for f in sorted(source.rglob('*.py')):
    rel=str(f.relative_to(source))
    data=f.read_bytes()
    blob=hashlib.sha1(b'blob %d\0'%len(data)+data).hexdigest()
    assert subprocess.check_output(['git','rev-parse',ref+':simulation/'+rel],text=True).strip()==blob
    blobs[rel]=blob
sys.path.insert(0,str(source))
from rua_r06.monitoring import MonitoredMotion, accept
from rua_r05.clock import SensorClock
from r04b_watchdog import receipt, observe
for name in ['rua_r06.monitoring','rua_r05.clock','r04b_watchdog','r02_clock']:
    assert Path(sys.modules[name].__file__).is_relative_to(source)

def tree(name):
    return ast.parse((source/name).read_bytes())

def execute(nodes,env):
    exec(compile(ast.Module(nodes,type_ignores=[]),'fixed-source','exec'),env)

def status(f):
    try:
        res=f()
        return res.get('status','ok') if type(res)==dict else 'ok'
    except Exception as e:
        return type(e).__name__+': '+str(e)

class Body:
    diagnostic=unknown=readonly=False
    def __init__(self):
        self.seen=set()
        self.log=NS(inflight=False)
        self.snapshot=dict(snapshot_id='snap',state_id='s')
        im=np.zeros((384,384,3),np.uint8)
        im[22,11]=[45,67,89]
        self.arm=NS(data={'agentview':im})
        self.events=[]
        self.delegated=[]
    def current(self):return {'id':'s','contact_checks':loaded}
    def event(self,k,**kw):self.events.append(k)
    def feedback(self,c,r):return r
    def actor(self,c,n,a):
        self.delegated.append(getattr(self,'active_monitor',None))
        return {'status':'delegated'}

class Trial(MonitoredMotion,Body):pass

loaded=dict(empty=False,supported=False,opposed_recent=True)
empty=dict(empty=True,supported=False,opposed_recent=False)
def schedule(s,c,p):
    return s.actor(c,'monitor_next_move',dict(pixel=p,snapshot_id='snap'))

pixels={}
for p in ([11,22],[383,383],[384,0],[-1,0],[11.0,22],[11],[True,22]):
    s=Trial()
    pixels[str(p)]=status(lambda:schedule(s,'watch',p))
    assert not s.delegated
s=Trial()
assert schedule(s,'valid',[11,22])['status']=='read'
spec=s.pending_monitor['spec']
assert spec==dict(pixel=[11,22],rgb=[45,67,89])
s.snapshot['snapshot_id']='changed'
stale=s.actor('m','move',{})
assert stale['status']=='not_started' and not s.delegated
s.actor('m2','move',{})
assert s.delegated==[None]
s=Trial()
schedule(s,'valid',[11,22])
replacement=status(lambda:schedule(s,'replace',[-1,5]))
s.actor('m','move',{})
old_after_failed_replacement=bool(s.delegated and s.delegated[-1])
cmd=dict(xyz=[0,0,.2],quat=[1,0,0,0],watch_pixel=spec)
normal={k:v for k,v in cmd.items() if k!='watch_pixel'}
worker=next(n for n in tree('panda11.py').body if isinstance(n,ast.FunctionDef) and n.name=='worker')
branches=[n for n in ast.walk(worker) if isinstance(n,ast.If)]
watch_branch,=[n for n in branches if ast.unparse(n.test).startswith('accept_watch(')]
watch_step,=[n for n in branches if "'watch_pixel' in cmd and brake is None"==ast.unparse(n.test)]
# Run only the image read + record, stop before any controller can run.
sample=watch_step.body[:next(i for i,n in enumerate(watch_step.body) if isinstance(n,ast.If))]
assert not any(isinstance(n,ast.Call) and ast.unparse(n.func) in ('step','env.step') for x in sample for n in ast.walk(x))
sensor_step,=[n for n in branches if ast.unparse(n.test)=='sensor' and 'clock.begin_command' in ast.unparse(n)]
def run_clock(watched,changed):
    image=np.zeros((384,384,3),np.uint8)
    if not changed:image[-23,11]=spec['rgb']
    env=dict(sensor=True,signal=None,clock=SensorClock(out),action='carry',count=4,key=('mock',),
             obs=dict(agentview_image=image),cmd=cmd,state=lambda:dict(time=.2),
             env=NS(sim=NS(data=NS(time=.2))))
    execute([sensor_step],env)
    if watched:execute(sample,env)
    env.update(key=('after',),count=5,cmd=normal)
    return status(lambda:execute([sensor_step],env))
clock={k:run_clock(*v) for k,v in {'ordinary':(False,False),'stable':(True,False),'changed':(True,True)}.items()}

guard={}
execute([n for n in tree('r01_a11_guard.py').body if isinstance(n,ast.FunctionDef) and n.name=='precheck'],guard)
def gate(facts,closed):
    return dict(precheck=status(lambda:guard['precheck'](facts,cmd)),
                worker=status(lambda:accept(cmd,legacy_transfer=False,sensor=True,continuous=True,closed=closed,facts=facts)))
# r01_scope.Scope alone has no track (A1Scope is a separate subclass).
bare_scope=not any(isinstance(n,ast.Attribute) and n.attr=='track' for n in ast.walk(tree('r01_scope.py')))
env=dict(accept_watch=accept,scope=NS(),cmd=normal,shift=False,sensor=False,continuous=False,g=-1)
legacy=status(lambda:execute([watch_branch],env))
control=out/'control'
control.mkdir()
def read(w):
    (control/'audit.jsonl').write_text(json.dumps(dict(action='carry',watch_result=w)))
    return receipt(out,'a',2,10)
w=dict(execution='a',start=2,end=10,brake=None)
receipts={key:status(lambda:read(dict(w,**v))) for key,v in
          dict(correct={},wrong_execution=dict(execution='x'),wrong_start=dict(start=1),wrong_end=dict(end=11)).items()}
report=dict(source=ref,blobs=blobs,clock=clock,ordinary_legacy_scope_no_track=bare_scope,legacy=legacy,
            pixels=pixels,stale=stale,replacement=replacement,prior_selection_retained=old_after_failed_replacement,
            airborne=gate(loaded,True),empty=gate(empty,False),receipts=receipts)
(out/'evidence.json').write_text(json.dumps(report,indent=2))
print({k:v for k,v in report.items() if k!='blobs'})
