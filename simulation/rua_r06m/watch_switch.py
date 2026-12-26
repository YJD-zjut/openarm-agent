"""Developer timing control, actual cameras/service; no physical action or policy."""
import json, os, sys
from pathlib import Path
from threading import Event
from time import monotonic_ns
from unittest.mock import patch

from jsonschema import Draft202012Validator
from .clip_local_service import Resident
from .semantic_watch import SemanticWatch

out=Path(os.environ['R04_OUTPUT'])
ready,deliver=Event(),Event()
clock={}
with Resident(out/'professional-service',out.name,'cpu',port=int(sys.argv[1])) as client:
    def controlled(view,queries):
        result=client.predict(view,queries)
        if not ready.is_set():
            clock['first_backend_return_ns']=monotonic_ns()
            ready.set()
            if not deliver.wait(30):raise TimeoutError('fixture synchronization')
        return result
    with SemanticWatch(semantic_port=19152,predictor=controlled) as driver:
        cfg,api,_,_=driver.setup()
        schemas={a['function']['name']:a['function']['parameters'] for a in api}
        s=driver.sim_class(cfg)
        (out/'run').write_text(s.run.name)
        def call(name,**args):
            Draft202012Validator(schemas[name]).validate(args)
            v=driver.call(s,name,args,dict(observations=[],calls=[],search=[]))
            with (out/'calls.jsonl').open('a') as fp:
                print(json.dumps(dict(tool=name,args=args,result=v,at=monotonic_ns()),allow_nan=False),file=fp)
            return v
        try:
            driver.started(s)
            t=s.d.time
            with patch.object(s,'_integrate',side_effect=AssertionError('unrequested step')):
                orig=call('watch_camera',views=['d415','d435'])['reference']
                key=call('watch_regions',reference=orig,camera='d415',description='blue cube')['watch_id']
                assert ready.wait(30)
                assert call('read_region_watch',watch_id=key)['cursor']==0
                current=call('watch_camera',views=['d435','d415'])['reference']
                clock['replaced_ns']=monotonic_ns()
                assert orig!=current and driver.readers[key].stop.is_set()
                assert call('watch_regions',reference=orig,camera='d415',description='blue cube')['error']
                deliver.set()
                driver.readers[key].thread.join()
                old,=call('read_region_watch',watch_id=key)['rows']
                assert old['stop_requested'] and old['archive']['reference']==orig
                assert clock['first_backend_return_ns']<clock['replaced_ns']<old['available_ns']
                fresh=call('watch_regions',reference=current,camera='d435',description='blue cube')['watch_id']
                reader=driver.readers[fresh]
                for _ in range(3000):
                    if reader.read()['cursor'] or reader.error:break
                    reader.thread.join(.01)
                row,=call('read_region_watch',watch_id=fresh)['rows']
                history=call('read_semantic_regions',query_id=old['query_id'])['recency']
                live=call('read_semantic_regions',query_id=row['query_id'])['recency']
                assert s.d.time==t and not s.ops
                assert history['historical'] and history['same_sim_time'] and history['invalidated_by']=='subscription_replaced'
                assert live['same_sim_time'] and live['historical'] is False
                assert row['archive']['reference']==current and row['archive']['camera']=='d435'
                assert row['state_id']!=old['state_id'] and row['query_id']!=old['query_id']
                assert call('stop_watch',reference=current)['recording'] is False
                reader.thread.join()
                ended=call('read_semantic_regions',query_id=row['query_id'])['recency']
                assert ended['historical'] and ended['invalidated_by']=='subscription_ended'
                assert all(x['action_authorization'] is None for x in (history,live,ended))
                assert len(client.records)==2 and all(x['delivered'] for x in client.records)
                report=dict(run=s.run.name,clocks=clock,late=old,current=row,old_read=history,
                            new_read=live,after_stop=ended,sim_time=t,operations=len(s.ops))
                (out/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False))
                print(s.run.name,t,old['components'],row['components'],flush=True)
        finally:
            deliver.set()
            s.close()
