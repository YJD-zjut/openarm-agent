"""Protocol test using a genuine observation. No arm actions."""
from rua_r04a.footprint import SupportProjection
from rua_r04a.optional import OptionalCapture
from backend import put
import json
class Candidate(SupportProjection,OptionalCapture):pass
e=Candidate('constant')
cfg,tools,goal,_=e.setup()
cfg['no_patches']=True
s=e.sim_class(cfg)
print('developer',s.run.name)
e.started(s)
ev=dict(calls=[],observations=[],search=[])
def call(n,**a):
    e.validate_arguments(s,n,a,e.tools_for(s,tools))
    r=e.call(s,n,a,ev)
    json.dumps(r,allow_nan=False)
    ev['calls'].append(dict(tool=n,args=a,result=r))
    return r
try:
    sid=call('get_robot_snapshot')['snapshot_id']
    state=(s.d.time,s.d.qpos.tobytes(),s.d.ctrl.tobytes())
    for flags in [{},{'support_projection':False},{'support_projection':True}]:
        r=call('visible_regions',camera='d415',snapshot_id=sid,box=[470,198,553,316],**flags)
        region,=r['regions']
        assert ('measurement' in region)==bool(flags.get('support_projection'))
        if 'measurement' in region:
            m=region['measurement']
            assert region['region_id']==m['region_id'] and m['action_permission'] is False
            assert m['pixels']==region['visible_geometry']['points']
            print(m['visible_spans_m'],m['opencv'])
    assert not s.ops and state==(s.d.time,s.d.qpos.tobytes(),s.d.ctrl.tobytes())
    call('get_robot_snapshot')
    try:call('visible_regions',camera='d415',snapshot_id=sid,box=[470,198,553,316],support_projection=True)
    except ValueError as exc:assert str(exc)=='stale_snapshot'
    else:raise AssertionError('stale')
finally:
    put(s.run/'developer.json',ev)
    s.close()
