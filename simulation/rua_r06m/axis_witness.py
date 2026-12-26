"""Developer-only single-world OpenArm test. No online model. No replay of E04."""
import json
from unittest.mock import patch
import numpy as np
from rua_r05m.b01 import prefix,out
from rua_r05m.simple_framework import SimpleRelocate
from .space import AxisSpace,RadialSpace
from plan import fk

class Candidate(AxisSpace,SimpleRelocate):
    pass

class Baseline(RadialSpace,SimpleRelocate):
    pass

p=Candidate(semantic_port=19152)
base=Baseline(semantic_port=19152)
assert p.setup()[1]==base.setup()[1]
s=prefix()
data=dict(run=s.run.name,probes=[])
try:
    p.started(s)
    ev=dict(observations=[],calls=[],search=[])
    def call(name,**args):
        return p.call(s,name,args,ev)
    sid=call('get_robot_snapshot')['snapshot_id']
    def state():
        return s.d.time,s.d.qpos.tobytes(),s.d.qvel.tobytes(),s.d.ctrl.tobytes(),len(s.ops),s.snap,s.planner.payload[1].tobytes()
    initial=state()
    with patch.object(s,'_integrate',side_effect=AssertionError('preview changed simulation')):
        assert call('check_placement',snapshot_id='stale',x_m=.28,y_m=-.2)['error']=='stale_snapshot'
        tcp=fk(s.d)[:2,3]
        group=[]
        for x,y in [(.5298424890006352,0.),(.5298424890006352,-.15),(.28,-.2)]:
            args=dict(snapshot_id=sid,x_m=x,y_m=y)
            current=call('check_placement',**args)
            original=base.call(s,'check_placement',args,ev)
            detail=current['relative_geometry'].pop('nominal_axis_scope')
            assert original==current and state()==initial
            data['probes'].append(dict(detail=detail,original=original))
            group.extend([dict(frame='base_xy',x_m=x,y_m=y),dict(frame='base_offset',x_m=x-tcp[0],y_m=y-tcp[1])])
        batch=call('placement_probes',snapshot_id=sid,points=json.loads(json.dumps(group)))
        data['batch']=batch
        assert len(batch['rows'])==6 and state()==initial and not batch['executed'] and batch['dispatch_authorization'] is None
        for i,row in enumerate(batch['rows']):
            one=data['probes'][i//2]
            np.testing.assert_allclose(row['relative_geometry']['nominal_axis_scope']['base_xy_excess_m'],one['detail']['base_xy_excess_m'],rtol=0,atol=1e-10)
            assert row['nominal_clear']==one['original']['nominal_route_found']==(i>=4)
        data['batch']=batch
    data['developer_action']=call('place_on_support',snapshot_id=sid,after_operation=1,x_m=.28,y_m=-.2)
    print('developer',s.run.name,data['developer_action']['status'],s.d.time)
finally:
    (out/'witness.json').write_text(json.dumps(data,indent=2))
    s.close()
