"""Frozen real policy prefix, autonomous suffix, origin relabeled at boundary."""
import live35 as L
from harness01.context import compact
from pathlib import Path
from harness01.live import attach
import json,sys,hashlib
def read(p):return json.loads(p.read_text())
m,k,arm=sys.argv[1:]
assert arm in ('CR','CP')
source=Path('runs')/read(Path('runs')/(m+'18f')/k/'run.json')['run']
i=next(r['turn'] for r in map(json.loads,open(source/(source.name+'.jsonl'))) if r['kind']=='presented')
t=L.task('B'+arm[1],k)
c=L.Cards(t,arm)
from types import SimpleNamespace
replay=SimpleNamespace(started=t.started,call=t.call,cameras=t.cameras)
attach(replay,'replay')
attach(t,'self')
live=t.call
t.call=lambda s,n,a,e:(replay.call if len(e['requests'])<=i else live)(s,n,a,e)
old=L.invoke
def invoke(d,p,send):
 j=c.i
 wire=compact(d)
 expect=read(source/f'{j}.visible.json') if j<i else None
 if j<i:
    assert wire==compact(expect)
    a=read(source/f'{j}.native.json')
    a.pop('usage',None)
    return a
 if j==i:
    f,=(Path('../../fork')/(m+k)/arm).glob('*.wire')
    assert json.dumps(wire).encode()==f.read_bytes()
    L.put(p/'handoff.json',dict(source=source.name,turn=j,sha=f.stem))
 return old(d,p,send)
L.invoke=invoke
L.run(k,experiment=t,model=c.model)
