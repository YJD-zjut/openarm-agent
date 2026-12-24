"""Developer-only concurrent archive consumption, no model or motion command."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import time
from queue import SimpleQueue
from rua_r06m.autonomous import PreviewRelocate
from rua_r06m.stream_reader import Reader

out=Path(os.environ['R04_OUTPUT'])
policy=PreviewRelocate(semantic_port=19156)
sim=policy.sim_class(policy.setup()[0])
policy.started(sim)
queue=SimpleQueue()
reader=Reader(sim.run)
rows=[]
events=[]
original=sim.publish

def publish(event):
    original(event)
    events.append(dict(event))
    queue.put(dict(event))

def consume():
    while (event:=queue.get()) is not None:
        rows.append(reader.receive(event))

try:
    sim.publish=publish
    print(sim.run,flush=True)
    with ThreadPoolExecutor(max_workers=1) as pool:
        task=pool.submit(consume)
        try:
            sim.watch_cameras(['d415','d435'])
            start=time.monotonic_ns()
            sim.step(300)
            end=time.monotonic_ns()
        finally:
            queue.put(None)
        task.result()
    assert len(rows)==len(events)>=4 and not sim.ops
    tests={}
    for case,change in [('source',dict(run='other')),('digest',dict(evidence='wrong')),
                        ('clock',dict(published_ns=time.monotonic_ns()+10**12)),
                        ('sample',dict(time_s=-1)),('duplicate',{}),('late',{})]:
        check=Reader(sim.run)
        if case=='duplicate':check.receive(events[0])
        if case=='late':check.receive(next(e for e in events[1:] if e['camera']==events[0]['camera']))
        try:check.receive(dict(events[0],**change))
        except ValueError as exc:
            tests[case]=str(exc)
            assert tests[case]==case
        else:raise AssertionError(case)
    result=dict(run=sim.run.name,start_ns=start,end_ns=end,rows=rows,negative=tests,
                ready_inside=sum(start<=r['ready_ns']<end and r['capture_ns']>=start for r in rows),
                scope='Read-only concurrent local consumer during simulated hold. No model, dispatch or correction.')
    (out/'receipts.json').write_text(json.dumps(result,indent=2))
    print(len(rows),result['ready_inside'],tests)
finally:sim.close()
