"""Replay archived camera publications only. No action, simulation or policy."""
import os,json,sys
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from copy import deepcopy
from .motion_read import Consumer,unpack
from .clip_local_service import Resident
from .semantic_watch import SemanticWatch

out=Path(os.environ['R04_OUTPUT'])
origin=Path('runs/3a077e9863bf4e04aac2c0d9e3762ee8')
root=out/origin.name
root.mkdir()
(root/'stream').symlink_to((origin/'stream').resolve())
raw=(origin/'stream.jsonl').read_bytes().splitlines(keepends=True)
pub=[json.loads(x) for x in raw]
assert all(pub[n]['camera']==['d415','d435'][n%2] for n in range(4))
ref=pub[0]['reference']
s=SimpleNamespace(run=root,watch_views=['d415','d435'],stream=SimpleNamespace(reference=ref))
report={'archive':origin.name,'scope':'historical publications only','negative':{}}
gate=Event()
entered=Event()
blocked=[]
def slow(packet):
    entered.set()
    if not gate.wait(60):raise RuntimeError('fixture coordination')
    blocked.append(packet)
def failed(packet):
    packet['source']['archive']['camera']='sink mutation'
    raise IOError('synthetic storage failure')
def wait(reader,count):
    with reader.changed:
        if not reader.changed.wait_for(lambda:len(reader.rows)>=count or reader.ended,60):
            raise TimeoutError('fixture coordination')
    assert not reader.error,reader.error
def publish(start):
    with (root/'stream.jsonl').open('ab') as f:f.write(b''.join(raw[start:start+2]))
def save():
    (out/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False))
publish(0)
with Resident(out/'professional-service',out.name,'cpu',port=int(sys.argv[1])) as client:
    with SemanticWatch(semantic_port=19152,predictor=client.predict) as policy:
        def start(cam):
            k=policy.call(s,'watch_regions',dict(camera=cam,reference=ref,description='blue cube'),{})['watch_id']
            return policy.readers[k]
        readers=[start(cam) for cam in ['d415','d435','d415']]
        a,b,other=readers
        sinks=[[] for _ in readers]
        consumers=[Consumer(r,x.append) for r,x in zip(readers,sinks)]
        broken=Consumer(a,failed)
        delay=Consumer(a,slow)
        try:
            for r in readers:wait(r,1)
            assert entered.wait(10)
            publish(2)
            for r in readers:wait(r,2)
            assert not blocked and not gate.is_set()
        finally:
            gate.set()
            for r in readers:r.stop.set()
            for r in readers:r.thread.join()
            for c in [*consumers,broken,delay]:c.thread.join()
        assert broken.error and broken.cursor==0 and delay.cursor==2 and len(blocked)==len(sinks[0])
        for x,y in zip(blocked,sinks[0],strict=True):
            assert dict(x,read_ns=y['read_ns'],prepared_ns=y['prepared_ns'])==y
        assert all(c.cursor==2 and not c.error for c in consumers)
        assert len(client.records)==6 and all(r['delivered'] for r in client.records)
        report.update(broken=broken.error,slow_cursor=delay.cursor,packets=sinks)
        for i in range(2):
            one,two,three=[x[i]['source'] for x in sinks]
            assert one['state_id']==two['state_id']==three['state_id']
            assert one['query_id']==three['query_id']!=two['query_id']
            assert one['archive']['camera']=='d415' and two['archive']['camera']=='d435'
        for label,bad in [('wrong_camera',b.rows[0]),('wrong_time',dict(a.rows[0],capture_ns=0)),
                          ('changed_state',dict(a.rows[0],state_id='other')),
                          ('wrong_revision',dict(a.rows[0],archive=a.rows[1]['archive']))]:
            try:unpack(a.feed,ref,'d415',a.description,bad)
            except ValueError as e:report['negative'][label]=str(e)
            else:raise AssertionError(label)
        journal=list(map(json.loads,(root/'local-semantic-regions/queries.jsonl').read_bytes().splitlines()))
        assert len(journal)==6
        for x in [r for reader in readers for r in reader.rows]:
            call,=[v for v in journal if (v['query_id'],v['start_ns'],v['end_ns'])==
                  (x['query_id'],x['inference_start_ns'],x['inference_end_ns'])]
            assert call['backend']['client_request_id'] in {r['request_id'] for r in client.records}
        report['requests_aligned']=all(x.get('inference_request_id')==v['backend']['client_request_id']
            for reader in readers for x in reader.rows for v in journal if v['start_ns']==x['inference_start_ns'])
        # Mutate only a client return after all worker and consumer threads have ended.
        original=deepcopy(a.rows)
        peek=a.read()
        peek['rows'][0]['archive']['camera']='client mutation'
        report['independent_reads']=a.read()['rows']==original
        save()
        print(report['negative'],report['broken'],report['requests_aligned'],report['independent_reads'],flush=True)
        if sys.argv[2]=='fixed':assert report['independent_reads'] and report['requests_aligned']
