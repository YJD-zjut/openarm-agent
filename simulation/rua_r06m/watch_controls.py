"""Offline concurrency controls with copied SWATCH3 publications and a synthetic predictor."""
from pathlib import Path
from types import SimpleNamespace
from threading import Event
from uuid import uuid4
import json,os,sys
import numpy as np
from .semantic_watch import SemanticWatch

out=Path(os.environ['R04_OUTPUT'])
original=Path('runs/46617b63b7ed49da89f14360ead15b63')
source=list(map(json.loads,(original/'stream.jsonl').read_bytes().splitlines()))[:4]
assert [x['camera'] for x in source]==['d415','d435']*2
fixed=sys.argv[1]=='independent'
def run(case):
    root=out/case/original.name
    folder=root/'stream'
    folder.mkdir(parents=True)
    published=source[:2] if case!='missing_peer' else [source[0],source[2],source[3]]
    if case=='late_peer':published=source[:1]
    ref=published[0]['reference']
    token=SimpleNamespace(log=published)
    s=SimpleNamespace(run=root,stream_dir=folder,watch_views=['d415','d435'],
                      stream=SimpleNamespace(reference=ref),subscriptions={ref:token},
                      d=SimpleNamespace(time=source[2]['time_s']),snap=None)
    for r in published:
        if r['camera']=={'broken_peer':'d435','broken_selected':'d415'}.get(case):continue
        (folder/r['file']).symlink_to((original/'stream'/r['file']).resolve())
    (root/'stream.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in published))
    entered=Event();gate=Event();waiting=Event()
    attempts=[]
    def predictor(view,queries):
        attempts.extend(queries)
        entered.set()
        if not gate.wait(10):raise TimeoutError('fixture synchronization')
        return [(np.zeros_like(view.depth),dict(synthetic=True))]
    class TestWatch(SemanticWatch):
        def _predict(self,*args):
            waiting.set()
            return super()._predict(*args)
    with TestWatch(semantic_port=19152,predictor=predictor) as driver:
        def call(name,**args):return driver.call(s,name,args,{})
        def start(desc):
            k=call('watch_regions',reference=ref,camera='d415',description=desc)['watch_id']
            return k,driver.readers[k]
        try:
            key,reader=start('active')
            if case=='late_peer':
                # Signal after poll so this does not depend on the scheduling of an inference.
                for _ in range(500):
                    if reader.feed.offset:break
                    reader.thread.join(.01)
                assert reader.feed.offset
                ready=reader.feed.log.last==1 and not reader.feed.pending
                gate.set()
                if ready:assert entered.wait(10)
                reader.stop.set();reader.thread.join()
                return dict(attempts=attempts,ready=ready)
            if case in ('broken_peer','broken_selected','missing_peer'):
                gate.set()
                # End once the first actual return or terminal error has been observed.
                for _ in range(500):
                    value=reader.read()
                    if value['cursor'] or value['error']:break
                    reader.thread.join(.01)
                reader.stop.set()
                reader.thread.join()
                return dict(attempts=attempts,error=reader.error,rows=reader.rows)
            assert entered.wait(10)
            assert call('read_region_watch',watch_id=key)['cursor']==0
            waiting.clear()
            second,other=start('queued')
            assert waiting.wait(10)
            assert call('end_region_watch',watch_id=second)['stopping']
            assert call('end_region_watch',watch_id=key)['stopping']
            gate.set()
            other.thread.join();reader.thread.join()
            assert not reader.error and not other.error
            first=call('read_region_watch',watch_id=key)
            assert first['cursor']==1 and first['rows'][0]['stop_requested']
            assert not call('read_region_watch',watch_id=key,after=1)['rows']
            assert call('read_region_watch',watch_id=key,after=2)['error']
            rid=first['rows'][0]['query_id']
            token.latest={'d415':published[0]}
            assert call('read_semantic_regions',query_id=rid)['recency']['historical']
            s.run=root.parent/uuid4().hex
            for name in ('read_region_watch','end_region_watch'):
                assert call(name,watch_id=key)['error']=='foreign run'
            return dict(attempts=attempts,late=first['rows'],queued=other.rows)
        finally:gate.set()

results={}
for name in ('broken_peer','broken_selected','missing_peer','late_peer','stop'):
    results[name]=run(name)
    print(name,results[name]['attempts'],results[name].get('error'),flush=True)
    (out/'result.json').write_text(json.dumps(results,allow_nan=False))
assert results['broken_selected']['error'] and not results['broken_selected']['attempts']
assert bool(results['broken_peer']['error'])!=fixed
assert not results['missing_peer']['error'] and results['missing_peer']['rows'][0]['archive']['revision']==3
assert results['late_peer']['ready']==fixed
assert results['stop']['attempts']==(['active'] if fixed else ['active','queued'])
