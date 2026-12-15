"""Reuse the original policy prefix through its second successful preview only."""
import live35 as L
from harness01.context import compact
from harness01.live import attach
from types import SimpleNamespace
from pathlib import Path
import sys,json
def read(p):return json.loads(p.read_text())
m,k,arm=sys.argv[1:]
assert arm in ('XR','XP','XA') and k=='U3' and m in ('CP','CG','FI')
source=Path('runs')/read(Path('runs')/(m+'18f')/k/'run.json')['run']
i=[a['i']+1 for a in read(source/'events.json')['calls'] if a['result'].get('preview',{}).get('options')][1]
assert all(x['tool'] in ('locate_object','get_robot_snapshot','prepare_grasp_preview') for x in read(source/'events.json')['calls'] if x['i']<i)
t=L.task(arm+m,k)
c=L.Cards(t,'CG' if m=='CG' else 'CP')
prior=t.call
def call(s,n,a,e):
 if len(e['requests'])!=i or arm=='XA':return prior(s,n,a,e)
 saved=c.cards
 c.cards={}
 c.mode='C'+arm[1]
 try:
    r=prior(s,n,a,e)
    assert c.pending
    return r
 finally:
    c.cards=saved
t.call=call
replay=SimpleNamespace(started=t.started,call=t.call,cameras=t.cameras)
attach(replay,'replay')
attach(t,'self')
live=t.call
t.call=lambda s,n,a,e:(replay.call if len(e['requests'])<=i else live)(s,n,a,e)
old=L.invoke
def invoke(d,p,send):
 j=c.i
 if j<i:
    assert compact(d)==compact(read(source/f'{j}.visible.json'))
    a=read(source/f'{j}.native.json')
    a.pop('usage',None)
    return a
 if j==i:
    w=compact(d)
    if arm!='XA':
        w['messages']=w['messages'][:-1]
    assert w==compact(read(source/f'{j}.visible.json'))
    L.put(p/'handoff.json',dict(source=source.name,turn=j,arm=arm))
 return old(d,p,send)
L.invoke=invoke
L.run(k,experiment=t,model=c.model)
