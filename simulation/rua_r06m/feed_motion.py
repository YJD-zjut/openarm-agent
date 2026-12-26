"""Developer stimulus. Single physical writer. Reader sees only publication files."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from threading import Event
from time import monotonic_ns
import numpy as np

from .autonomous import PreviewRelocate
from .openarm_feed import OpenArmFeed


def write(path, value):
    with path.open('x') as f:
        json.dump(value,f,indent=2,allow_nan=False)


def consume(feed, closed):
    # Delay only the independent reader between file checks, never the robot.
    while True:
        ended = closed.is_set()
        feed.poll()
        if ended:
            feed.finish_publications()
        while (item := feed.box.take()) is not None:
            packet = item['source']
            readings = {}
            for camera in packet['views']:
                obs = feed.observation(packet,camera)
                readings[camera] = dict(rgb_sha256=sha256(obs.rgb.tobytes()).hexdigest(),
                                        valid=int(obs.view.valid.sum()))
            feed.box.finish(item['seq'],dict(kind='rgbd_verified',readings=readings))
        if ended:
            return
        closed.wait(.01)


def measure(out, run, previous, dispatch):
    read = lambda p: list(map(json.loads,p.read_bytes().splitlines()))
    log = read(out/'queue.jsonl')
    rows = {r['seq']:r for r in log if r['kind']=='queued'}
    returned = {r['seq']:r for r in log if r['kind']=='returned'}
    stages = json.loads((run/'stages.json').read_bytes())
    events = read(run/'stream.jsonl')
    results=[]
    with np.load(run/'physics.npz') as new, np.load(previous/'physics.npz') as old:
        equal = {name:bool(np.array_equal(new[name],old[name])) for name in old.files}
        t, q, v = new['time'], new['qpos'], new['qvel']
    for seq, item in rows.items():
        p = item['source']
        end = returned.get(seq,{}).get('ns')
        i = int(np.argmin(abs(t-p['sim_s'])))
        during = bool(end and dispatch['start_ns']<=p['capture_ns']<=end<dispatch['end_ns'])
        later = [r['source'] for r in rows.values() if end and
                 end < r['source']['capture_ns'] and p['sim_s']<r['source']['sim_s']]
        # Bound progress by a later camera start. No atomic wall-to-step mapping.
        before_later = bool(during and later and later[0]['capture_ns'] < dispatch['end_ns'])
        results.append(dict(seq=seq, revision=p['step'], sim_s=p['sim_s'],
            phase=[s['label'] for s in stages if s['initial_time'] <= p['sim_s'] < s['finished_time']],
            sampling_dt_s=float(t[i]-p['sim_s']),nearest_joint_speed=float(np.linalg.norm(v[i,9:16])),
            joint_max_difference=float(np.max(abs(q[i,9:16]-p['state']['joints'][9:16]))),
            during_call=during, before_later_sample=before_later,
            later_revision=later[0]['step'] if before_later else None,
            changed_joint_span_rad=float(np.linalg.norm(np.subtract(later[0]['state']['joints'][9:16],
                                     p['state']['joints'][9:16]))) if before_later else None,
            first_capture_to_finish_ms=(end-p['capture_ns'])/1e6 if end else None,
            publication_to_finish_ms=(end-max(r['published_ns'] for r in p['views'].values()))/1e6 if end else None))
    record = dict(run=run.name, previous=previous.name, physics_array_equality=equal,
        contacts_equal=(run/'contacts.json').read_bytes()==(previous/'contacts.json').read_bytes(),
        native=len(events), states=len(rows), verified=len(returned),
        during=sum(r['during_call'] for r in results),
        before_later_sample=sum(r['before_later_sample'] for r in results),
        sampling=results, dispatch=dispatch, scope='Explicit simulation stimulus, no model input or intervention')
    write(out/'result.json', record)
    print({k:v for k,v in record.items() if k!='sampling'},flush=True)
    assert all(set(r['source']['views'])=={'d415','d435'} for r in rows.values())
    assert [r['revision'] for r in events]==[v['revision'] for r in rows.values() for v in r['source']['views'].values()]
    assert record['before_later_sample'] and all(equal.values()) and record['contacts_equal']


def main(previous):
    out = Path(os.environ['R04_OUTPUT'])
    policy = PreviewRelocate(semantic_port=19156)  # no semantic query
    sim = policy.sim_class(policy.setup()[0])
    run = sim.run
    print(run, flush=True)
    try:
        policy.started(sim)
        sim.get_robot_snapshot()
        option, = sim.preview(sim.snap,'d415',0)['options']
        since = monotonic_ns()
        sub = sim.watch_cameras(['d415','d435'])
        closed = Event()
        with (out/'queue.jsonl').open('x') as f, ThreadPoolExecutor(max_workers=1) as pool:
            def emit(kind,**fields):
                print(json.dumps(dict(kind=kind,ns=monotonic_ns(),**fields),allow_nan=False),file=f,flush=True)
            feed = OpenArmFeed(run,sub['reference'],sub['views'],emit,live_after_ns=since)
            future = pool.submit(consume,feed,closed)
            try:
                start = monotonic_ns()
                result = sim.dispatch('execute_grasp_attempt',preview_id=option['preview_id'],after_operation=0)
                end = monotonic_ns()
                dispatch = dict(reference=sub['reference'],attach_ns=since,start_ns=start,end_ns=end,
                                status=result['status'],locked=sim.locked,reason=result.get('reason'))
                write(out/'dispatch.json',dispatch)
            finally:
                closed.set()
            future.result()
    finally:
        sim.close()
    measure(out,run,previous,dispatch)


if __name__=='__main__':
    main(Path(sys.argv[1]))
