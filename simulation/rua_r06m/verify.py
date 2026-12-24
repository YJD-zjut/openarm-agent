"""Isolated developer witness, no model. Never call from the agent."""
import json
from rua_r05m.b01 import SimpleRelocate,prefix,out
from rua_r06m.space import Space,fk
from unittest.mock import patch

class Candidate(Space,SimpleRelocate):
    pass

s=prefix()
try:
    agent=Candidate(semantic_port=19152)
    cfg,api,task,_=agent.setup()
    agent.started(s)
    sid=agent.call(s,'get_robot_snapshot',{},dict(observations=[],calls=[],search=[]))['snapshot_id']
    def state():
        return (s.snap,s.d.time,len(s.ops),s.d.qpos.tobytes(),s.d.qvel.tobytes(),s.d.ctrl.tobytes(),s.planner.payload[1].tobytes())
    old=state()
    x,y=fk(s.d)[:2,3]
    points=[dict(frame='base_xy',x_m=a,y_m=b) for a,b in [(.5,0),(.6,.1),(.4,.1),(.3,0),(.28,-.2)]]
    points.append(dict(frame='base_offset',x_m=float(.28-x),y_m=float(-.2-y)))
    def call(key):
        return agent.call(s,'placement_probes',dict(snapshot_id=key,points=points),{})
    with patch.object(s,'_integrate',side_effect=AssertionError('write')):
        assert call('old')['error']=='stale_snapshot'
        data=call(sid)
    assert old==state()
    (out/'probes.json').write_text(json.dumps(data,indent=2))
    assert [r['nominal_clear'] for r in data['rows']]==[False]*4+[True]*2
    assert sum('first_predicted_pair' in c for c in data['rows'][3]['checks'])==4
    print('held original 4 refusals, equivalent absolute/relative clear, stale denied, state preserved')
finally:
    s.close()
