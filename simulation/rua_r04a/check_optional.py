from rua_r04a.optional import OptionalCapture
from rua_r04a.close_contract import close_schema
from backend import put
from jsonschema import validate
e=OptionalCapture('change')
cfg,tools,goal,b=e.setup()
s=e.sim_class(cfg)
print('developer',s.run.name)
e.started(s)
ev=dict(observations=[],calls=[],search=[])
def invoke(n,**a):
    api=e.tools_for(s,tools)
    assert e.tools_for(s,api)==api
    e.validate_arguments(s,n,a,api)
    result=e.call(s,n,a,ev)
    ev['calls'].append(dict(name=n,args=a,result=result))
    print(n,result.get('status'),result.get('error'),s.d.time)
    assert not s.locked and not result.get('error') and (n not in e.writes or result.get('status')=='completed')
    return result
try:
    invoke('get_robot_snapshot')
    assert s.stream is None
    r=invoke('get_robot_snapshot',record_views=['d415'])
    ref=r['recording']['reference']
    r=invoke('get_robot_snapshot',record_views=['d435'])
    assert r['recording']==dict(started=False,reason='existing_subscription_preserved',reference=ref,views=['d415'])
    p=invoke('prepare_grasp_preview',snapshot_id=s.snap,view='d415',index=1)['options'][0]
    invoke('execute_grasp_attempt',preview_id=p['preview_id'],after_operation=0)
    m=invoke('read_recorded_region',reference=ref,camera='d415',box=[289,173,309,193])
    assert m['action_snapshot'] is False and len(s.ops)==1
    print(len(m['samples']),[a['rgb_median'] for a in m['samples'] if 1.5<=a['t']<4])
    invoke('stop_watch',reference=ref)
    assert s.stream is None
    assert invoke('read_recorded_region',reference=ref,camera='d415',box=[289,173,309,193])==m
finally:
    put(s.run/'developer.json',ev)
    s.close()
