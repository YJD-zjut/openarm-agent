"""Replay actual preview results at the candidate dispatch boundary, no model or integration."""
import json,sys,hashlib
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from rua_r06m.autonomous import BodyRelocate,PreviewRelocate
from rua_r06m import space
from rua_r05m import placement_preview

root=Path(sys.argv[1])
class Sim:
    def __init__(self,sid):
        self.sid=sid
        self.ops=[]
        self.d=SimpleNamespace(time=11.716)
        self.planner=SimpleNamespace(payload=object())
    def current(self,key):
        if key!=self.sid:raise ValueError('stale_snapshot')
    def touch(self):return set()
agent=BodyRelocate(semantic_port=19152)
baseline=PreviewRelocate(semantic_port=19152)
rows=[]
for i in range(31,40):
    raw=(root/f"{i+1}.request.json").read_bytes()
    msg=json.loads(raw)["messages"][-1]
    source=json.loads(msg["content"])
    response=json.loads((root/f"{i}.response.json").read_bytes())
    call,=[x for x in response['choices'][0]['message']['tool_calls'] if x['id']==msg['tool_call_id']]
    args=json.loads(call['function']['arguments'])
    sid=args['snapshot_id']
    sim=Sim(sid)
    T=np.eye(4)
    T[:3,3]=source['geometry']['current_tcp']
    xy=source['geometry']['requested_xy']
    points=[dict(frame='base_xy',x_m=xy[0],y_m=xy[1]),dict(frame='base_offset',x_m=xy[0]-T[0,3],y_m=xy[1]-T[1,3]),{}]
    def replay(s,snapshot_id,x_m,y_m):
        s.current(snapshot_id)
        assert np.allclose([x_m,y_m],xy,atol=1e-12,rtol=0)
        return source
    # Reproduce BODY4: positional-only naming in the fake fails keyword dispatch.
    with patch.object(placement_preview,'preview',new=lambda s,key,x,y:source):
        broken=baseline.call(sim,'check_placement',args,{})
        assert 'unexpected keyword argument' in broken['error'] and broken['executed'] is False
    with patch.object(space,'fk',return_value=T),patch.object(space,'preview',side_effect=replay),patch.object(placement_preview,'preview',side_effect=replay):
        single=agent.call(sim,'check_placement',args,{})
        old=baseline.call(sim,'check_placement',args,{})
        assert old==source and 'relative_geometry' not in old, old.get('error')
        metrics=single.pop('relative_geometry')
        assert single==old
        raw_batch=dict(snapshot_id=sid,points=points)
        # BODY5 created numpy offsets directly, bypassing the tool JSON boundary.
        assert type(points[1]["x_m"]) is np.float64
        for driver in (baseline,agent):
            rejected=driver.call(sim,"placement_probes",raw_batch,{})
            assert rejected["rows"][1]["error"]=="invalid_metres", rejected
        batch=json.loads(json.dumps(raw_batch,allow_nan=False))
        assert type(batch["points"][1]["x_m"]) is float
        actual=agent.call(sim,'placement_probes',batch,{})
        original=baseline.call(sim,'placement_probes',batch,{})
        for item in actual['rows'][:2]:
            assert item.pop('relative_geometry')==metrics
        assert actual==original and actual['rows'][2]['error']=='invalid_point'
        assert actual['executed'] is False and actual['dispatch_authorization'] is None
        for name,params in [('check_placement',args),('placement_probes',batch)]:
            stale=dict(params,snapshot_id='old')
            assert agent.call(sim,name,stale,{})==baseline.call(sim,name,stale,{})==dict(error='stale_snapshot',executed=False)
        assert not sim.ops and sim.d.time==11.716
    rows.append(dict(turn=i,sha256=hashlib.sha256(raw).hexdigest(),metrics=metrics))
print('9 original previews; equivalent Base and relative batch, mixed invalid, both stale paths, unchanged route evidence')
Path('body.json').write_text(json.dumps(dict(rows=rows,scope='Actual driver methods with replayed planner, synthetic simulation state. No dispatch, model or physics claim.'),indent=2))
