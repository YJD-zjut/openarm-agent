"""Frozen real policy prefix, autonomous suffix, origin relabeled at boundary."""
import live35 as L
from harness01.context import compact
from pathlib import Path
from harness01.live import attach
import json,sys,hashlib
def read(p):return json.loads(p.read_text())
m,k,arm=sys.argv[1:]
assert arm in ('DN','DI')
source=Path('runs')/read(Path('runs')/(m+'18f')/k/'run.json')['run']
i=next(r['turn'] for r in map(json.loads,open(source/(source.name+'.jsonl'))) if r['kind']=='presented')
t=L.task(arm,k)
c=L.Cards(t,'CP')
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
    f,=(Path('../../fork')/(m+k)/'CP').glob('*.wire')
    assert json.dumps(wire).encode()==f.read_bytes()
    import copy
    d=copy.deepcopy(d)
    extra={'DN':'请结合当前观测和已有工具结果，认真复核抓取预览及后续操作是否合适，再自主选择下一步。','DI':'先独立辨认夹指间预计夹到的物体，再和任务目标比较。定位请求的名称不能证明所指物体身份。请自主选择下一步。'}[arm]
    d['messages'][-1]['content'][0]['text']+=' '+extra
    L.put(p/'handoff.json',dict(source=source.name,turn=j,sha=f.stem,extra=extra))
 return old(d,p,send)
L.invoke=invoke
L.run(k,experiment=t,model=c.model)
