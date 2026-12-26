"""Developer transport experiment. Real local CLIPSeg, one protected physics writer.

No autonomous policy or control from perception. Source snapshots stay frozen.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from threading import Event,Lock
from time import monotonic_ns
import numpy as np

from .autonomous import PreviewRelocate
from .openarm_feed import OpenArmFeed
from .probability_regions import segment_observation

OUT=Path(os.environ['R04_OUTPUT'])

def save(path,record):
    with path.open('x') as f:json.dump(record,f,indent=2,allow_nan=False)

def main(reference,*,predictor=None):
    policy=PreviewRelocate(semantic_port=19156)
    sim=policy.sim_class(policy.setup()[0])
    ended,finished,started,analyzing=Event(),Event(),Event(),Event()
    emit_lock=Lock();professionals=[];clock={};manual=[]
    events=OUT/'events.jsonl'
    def emit(kind,**fields):
        with emit_lock,events.open('a') as f:
            print(json.dumps(dict(kind=kind,ns=monotonic_ns(),**fields),allow_nan=False),file=f,flush=True)
    def poll(feed):
        try:
            while True:
                terminal=ended.is_set()
                feed.poll()
                if analyzing.is_set() and not manual:
                    feed.request(1,'developer explicitly requested earlier D415 while analysis busy')
                    manual.append(dict(ns=monotonic_ns(),revision=1))
                if terminal:
                    feed.finish_publications();return
                ended.wait(.01)
        finally:finished.set()
    def perceive(feed):
        started.wait()
        while True:
            item=feed.box.take()
            if item is None:
                if finished.is_set():return
                finished.wait(.01);continue
            source=item['source']
            if item['request'] is None and source['capture_ns']<clock['start']:
                feed.box.finish(item['seq'],dict(kind='developer baseline retained without analysis'))
                continue
            analyzing.set()
            result=[]
            for camera in source['views']:
                t=monotonic_ns()
                row=dict(seq=item['seq'],request=item['request'],camera=camera,source=source,start_ns=t,
                         request_role='developer fixed professional query',description='blue cube')
                try:
                    obs=feed.observation(source,camera)
                    regions=segment_observation(obs,'blue cube',predictor=predictor)
                    stem=str(item['seq'])+'-'+camera
                    target=OUT/(stem+'.npz')
                    np.savez_compressed(target,probability=regions.probability,labels=regions.labels)
                    row.update(end_ns=monotonic_ns(),result=regions.page(),file=target.name,
                               output_sha256=sha256(target.read_bytes()).hexdigest())
                    packet=OUT/(stem+'-source.npz')
                    np.savez_compressed(packet,rgb=obs.rgb,z=obs.view.depth,K=obs.K,
                        T=np.asarray(obs.view.source['T_base_camera']),body=json.dumps(obs.body),
                        identity=json.dumps(obs.identity.__dict__))
                    row.update(input_file=packet.name,input_sha256=sha256(packet.read_bytes()).hexdigest())
                except Exception as exc:
                    row.update(end_ns=monotonic_ns(),error=type(exc).__name__,reason=str(exc))
                professionals.append(row);result.append(row)
                emit('professional_return',record=row)
                if 'error' in row:
                    feed.box.finish(item['seq'],dict(kind='professional error; no resubmission'))
                    return
            feed.box.finish(item['seq'],dict(kind='professional complete',rows=len(result)))
    run=sim.run
    try:
        policy.started(sim)
        sim.get_robot_snapshot()
        option,=sim.preview(sim.snap,'d415',0)['options']
        attach=monotonic_ns()
        watch=sim.watch_cameras(['d415','d435'])
        feed=OpenArmFeed(run,watch['reference'],watch['views'],emit,live_after_ns=attach)
        with ThreadPoolExecutor(max_workers=2) as pool:
            sensor=pool.submit(poll,feed);vision=pool.submit(perceive,feed)
            try:
                clock['start']=monotonic_ns();started.set()
                reply=sim.dispatch('execute_grasp_attempt',preview_id=option['preview_id'],after_operation=0)
                clock['end']=monotonic_ns()
                dispatch=dict(start_ns=clock['start'],end_ns=clock['end'],result=reply,locked=sim.locked)
                save(OUT/'dispatch.json',dispatch)
            finally:ended.set()
            sensor.result();vision.result()
    finally:sim.close()
    logged=[json.loads(x) for x in events.read_bytes().splitlines()]
    queued=[r['source'] for r in logged if r['kind']=='queued' and r['request'] is None]
    for row in professionals:
        later=next((s for s in queued if row['end_ns']<s['capture_ns']<clock['end']
                    and s['sim_s']>row['source']['sim_s']),None)
        row['returned_during_dispatch']=clock['start']<=row['start_ns']<=row['end_ns']<clock['end']
        row['before_later_captured_state']=bool(row['returned_during_dispatch'] and later)
        row['later_revision']=later['step'] if row['before_later_captured_state'] else None
        row['capture_to_return_ms']=(row['end_ns']-row['source']['capture_ns'])/1e6
    with np.load(run/'physics.npz') as actual,np.load(reference/'physics.npz') as old:
        equality={k:bool(np.array_equal(actual[k],old[k])) for k in old.files}
    report=dict(run=run.name,reference=reference.name,dispatch=dispatch,manual_request=manual,
        physical_arrays_equal=equality,contacts_equal=(run/'contacts.json').read_bytes()==(reference/'contacts.json').read_bytes(),
        professional_calls=len(professionals),rows=professionals,
        queued_states=len(queued),replaced=sum(r['kind']=='replaced' for r in logged),
        during=sum(r['returned_during_dispatch'] for r in professionals),
        before_later_state=sum(r['before_later_captured_state'] for r in professionals),
        manual_consumed=[r['camera'] for r in professionals if r['request'] is not None],
        scope='Developer action and professional query scheduling only. Actual recorded model predictions, no semantic truth, policy use, motor intervention or general real-time claim.')
    save(OUT/'result.json',report)
    print({k:report[k] for k in ('run','physical_arrays_equal','contacts_equal','professional_calls','queued_states','replaced','during','before_later_state','manual_consumed')},flush=True)
    assert all(equality.values()) and report['contacts_equal']

if __name__=='__main__':
    import sys
    main(Path(sys.argv[1]))
