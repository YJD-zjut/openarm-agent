"""Matched developer grasp. Same simulator capture, only receiver scheduling differs."""
import json
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from queue import SimpleQueue
from time import monotonic_ns

import numpy as np

from rua_r06m.stream_reader import Reader
from rua_r06m.autonomous import PreviewRelocate

out = Path(os.environ['R04_OUTPUT'])


def witness(mode):
    policy = PreviewRelocate(semantic_port=19156)
    sim = policy.sim_class(policy.setup()[0])
    print(mode, sim.run, flush=True)
    queue = SimpleQueue()
    reader = Reader(sim.run)
    rows = []
    publish_original = sim.publish

    def publish(event):
        publish_original(event)
        queue.put(dict(event))

    def consume():
        while (event := queue.get()) is not None:
            rows.append(reader.receive(event))

    try:
        policy.started(sim)
        sim.get_robot_snapshot()
        option, = sim.preview(sim.snap,'d415',0)['options']
        sim.publish = publish
        sim.watch_cameras(['d415','d435'])
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(consume) if mode=='parallel' else None
            try:
                start = monotonic_ns()
                result = sim.dispatch('execute_grasp_attempt', preview_id=option['preview_id'], after_operation=0)
                end = monotonic_ns()
            finally:
                queue.put(None)
            if future is None:
                consume()
            else:
                future.result()
        record = dict(run=sim.run.name, mode=mode, start=start, end=end,
                      status=result['status'], reason=result.get('reason'),
                      rows=rows, lock=sim.locked, simulated_end=sim.d.time,
                      finger_contacts=sorted(sim.touch()), registered=sim.planner.payload is not None,
                      ready_during=sum(start<=r['capture_ns']<=r['ready_ns']<end for r in rows))
        (out/(mode+'.json')).write_text(json.dumps(record,indent=2))
        print(mode,record['status'],len(rows),record['ready_during'],flush=True)
    finally:
        sim.close()
    assert result['status']=='completed' and not sim.locked
    return sim.run, record


a,x = witness('serial')
b,y = witness('parallel')
with np.load(a/'physics.npz') as first,np.load(b/'physics.npz') as second:
    same = {k:np.array_equal(first[k],second[k]) for k in first.files}
    samples = len(first['time'])
    span = np.ptp(first['qpos'][:,9:16],axis=0).tolist()
keys = ('camera','sim_s','operation_count','rgb_sha256','positive_finite')
def sequence(record):
    return [tuple(r[k] for k in keys) for r in record['rows']]
report = dict(physics_equal=same,logged_samples=samples,right_joint_spans_rad=span,
              rgb_sequence_equal=sequence(x)==sequence(y),
              contacts_equal=(a/'contacts.json').read_bytes()==(b/'contacts.json').read_bytes(),
              serial=x['ready_during'],parallel=y['ready_during'],
              scope='Developer grasp, synchronous capture. Reader only, no inference or change of control.')
(out/'comparison.json').write_text(json.dumps(report,indent=2))
print(report)
assert all(same.values()) and report['contacts_equal'] and report['rgb_sequence_equal']
assert x['ready_during']==0 and y['ready_during']>0
