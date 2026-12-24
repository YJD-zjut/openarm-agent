"""New developer witness, never used to prescribe a model goal or action."""
from rua_r05m.b01 import *
from rua_r05m.placement_preview import PlacementPreview
from unittest.mock import patch

class Test(PlacementPreview,SimpleRelocate):pass

s=prefix()
p=Test(semantic_port=19152)
p.setup()
p.started(s)
ev=dict(observations=[],calls=[],search=[])
rows=[]
def call(n,**a):
    r=p.call(s,n,a,ev)
    rows.append(dict(name=n,args=a,result=r))
    (out/'evidence.json').write_text(json.dumps(dict(run=s.run.name,rows=rows),indent=2))
    print(n,r.get('status'),r.get('error'),r.get('nominal_route_found'),flush=True)
    return r
try:
    snap=call('get_robot_snapshot')['snapshot_id']
    state=lambda:(s.d.time,s.d.qpos.tobytes(),s.d.ctrl.tobytes(),s.d.qvel.tobytes(),s.snap,len(s.ops),s.planner.payload[1].tobytes())
    before=state()
    with patch.object(s,'_integrate',side_effect=AssertionError('movement')):
        assert call('check_placement',snapshot_id='old',x_m=.3,y_m=-.09)['error']=='stale_snapshot'
        for x,y,expected in [(.5,0,False),(.6,.1,False),(.28,-.2,True)]:
            r=call('check_placement',snapshot_id=snap,x_m=x,y_m=y)
            assert r['nominal_route_found']==expected and state()==before
            if not expected:
                assert min(r['geometry']['high_low_min_wrist_distance'])>r['geometry']['shoulder_to_wrist_upper_bound']
    failed=call('place_on_support',snapshot_id=snap,after_operation=1,x_m=.5,y_m=0.)
    assert failed['status']=='stopped' and 'placement_geometry' in failed
    assert not s.snap and len(s.ops)==2
    snap=call('get_robot_snapshot')['snapshot_id']
    r=call('place_on_support',snapshot_id=snap,after_operation=2,x_m=.28,y_m=-.2)
    print('outcome',r.get('reason'),s.touch(),s.d.time,flush=True)
finally:s.close()
