"""Developer-only isolated held-state comparison, never registered as an agent tool."""
import json,sys
from unittest.mock import patch
import numpy as np
from rua_r05m.b01 import prefix,out
from rua_r06m.autonomous import PreviewRelocate, BodyRelocate, RadialRelocate
from rua_r06m.space import fk

s=prefix()
try:
    base=PreviewRelocate(semantic_port=19152)
    radial='--radial' in sys.argv
    candidate=(RadialRelocate if radial else BodyRelocate)(semantic_port=19152)
    candidate.started(s)
    sid=candidate.call(s,'get_robot_snapshot',{},dict(observations=[],calls=[],search=[]))['snapshot_id']
    def state():
        return (s.snap,s.d.time,len(s.ops),s.d.qpos.tobytes(),s.d.qvel.tobytes(),
                s.d.ctrl.tobytes(),s.planner.payload[1].tobytes(),s.planner.allowed)
    initial=state()
    x,y=fk(s.d)[:2,3]
    points=[dict(frame='base_xy',x_m=a,y_m=b) for a,b in [(.5,0),(.6,.1),(.4,.1),(.3,0),(.28,-.2)]]
    points.append(dict(frame='base_offset',x_m=float(.28-x),y_m=float(-.2-y)))
    args=dict(snapshot_id=sid,points=points)
    with patch.object(s,'_integrate',side_effect=AssertionError('unexpected simulation write')):
        for driver in (base,candidate):
            assert driver.call(s,'placement_probes',dict(args,snapshot_id='old'),{})['error']=='stale_snapshot'
        original=base.call(s,'placement_probes',args,{})
        actual=candidate.call(s,'placement_probes',args,{})
        assert initial==state()
        (out/'probes.json').write_text(json.dumps(dict(original=original,candidate=actual),indent=2))
        assert original['dispatch_authorization'] is None and not actual['executed']
        assert [r['nominal_clear'] for r in original['rows']]==[False]*4+[True]*2
        for i,(row,old) in enumerate(zip(actual['rows'],original['rows'],strict=True)):
            a,b=row['base_xy_m']
            single=dict(snapshot_id=sid,x_m=a,y_m=b)
            one=candidate.call(s,'check_placement',single,{})
            before=base.call(s,'check_placement',single,{})
            delta=one.pop('relative_geometry')
            assert one==before and row['checks']==before['checks']
            assert delta==row.pop('relative_geometry') and row==old
            np.testing.assert_allclose(delta['base_xy_from_current_tcp_m'],[a-x,b-y],atol=1e-12,rtol=0)
            if radial:
                bounds=delta['nominal_radial_bounds']
                for phase,margin in zip(('high','low'),delta['high_low_wrist_bound_margin_m']):
                    band=bounds[phase]
                    assert (margin>=0)==(band.get('signed_margin_m',-1)>=0)
                print(bounds,flush=True)
            assert initial==state()
            print(i,old['nominal_clear'],delta['high_low_wrist_bound_margin_m'],flush=True)
        assert actual==original
    print('native held preview parity, 6 batch rows, 6 singles, stale denied; no change to state')
finally:
    s.close()
