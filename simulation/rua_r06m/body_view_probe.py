"""Development fixture. Fixed physical actions never enter the optional driver."""
import json,os
from pathlib import Path
from unittest.mock import patch

import numpy as np
from jsonschema import Draft202012Validator
from plan import fk
from .body_view import BodyView
from .cross_view import CrossView

out=Path(os.environ['R04_OUTPUT'])
new=BodyView(semantic_port=19152)
old=CrossView(semantic_port=19152)
cfg,api,task,budget=new.setup()
assert (cfg,api,task,budget)==old.setup() and new.writes==old.writes
tools={x['function']['name']:x['function']['parameters'] for x in api}
assert len(tools)==len(api)==39
s=new.sim_class(cfg)
print(s.run.name,flush=True)
(out/'run').write_text(s.run.name)
ev=dict(observations=[],calls=[],search=[])
records=[]
def call(name,driver=new,**args):
    Draft202012Validator(tools[name]).validate(args)
    r=driver.call(s,name,args,ev)
    records.append(dict(tool=name,driver=type(driver).__name__,args=args,result=r))
    return r
def save():
    (out/'result.json').write_text(json.dumps(dict(run=s.run.name,records=records),indent=2,allow_nan=False))
def state():
    return (s.snap,len(s.ops),s.d.time,s.d.qpos.tobytes(),s.d.qvel.tobytes(),
            s.d.ctrl.tobytes(),s.locked,s.planner.payload[1].tobytes(),s.planner.allowed)
def check_relative(r,T):
    geom=r['capture_relative']
    offset=np.asarray(geom['visible_median_base_m'])-T[:3,3]
    np.testing.assert_allclose(geom['offset_from_capture_tcp_base_m'],offset,rtol=0,atol=1e-10)
    np.testing.assert_allclose(geom['offset_from_capture_tcp_local_m'],np.linalg.solve(T[:3,:3],offset),rtol=0,atol=1e-10)
    np.testing.assert_allclose(list(geom['tcp_axes_in_base'].values()),T[:3,:3].T,atol=1e-10,rtol=0)
try:
    new.started(s)
    first=call('get_robot_snapshot')['snapshot_id']
    T=fk(s.d).copy()
    item=call('segment_evidence',source_kind='snapshot',camera='d415',snapshot_id=first,description='blue cube')
    patch_id=item['result']['regions'][0]['region_id']
    args=dict(query_id=item['query_id'],region_id=patch_id)
    before=call('read_semantic_regions',**args)
    check_relative(before,T)
    assert not before['recency']['historical']
    opt,=s.preview(first,'d415',0)['options']
    op=s.dispatch('execute_grasp_attempt',preview_id=opt['preview_id'],after_operation=0)
    assert op['status']=='completed' and s.planner.payload and not s.locked
    held=call('get_robot_snapshot')['snapshot_id']
    assert held!=first and len(s.ops)==1
    print('held',s.d.time,flush=True)
    initial=state()
    with patch.object(s,'_integrate',side_effect=AssertionError('unexpected integration')):
        past=call('read_semantic_regions',**args)
        assert past['capture_relative']==before['capture_relative'] and past['recency']['historical']
        check_relative(past,T)
        assert not np.allclose(T,fk(s.d))
        a=call('read_semantic_regions',driver=old,**args)
        assert {k:v for k,v in past.items() if k!='capture_relative'}==a
        for sid in [first,held]:
            v=call('project_region_to_view',**args,camera='d435',source_kind='snapshot',snapshot_id=sid)
            if sid==first:assert v['recency']['historical'] and v['source_recency']['historical']
            else:assert v.get('error') and 'coverage' not in v
        assert call('check_placement',snapshot_id=first,x_m=.28,y_m=-.2)['error']=='stale_snapshot'
        points=[]
        for x,y in ((.5298424890006352,0.),(.28,-.2)):
            p=dict(snapshot_id=held,x_m=x,y_m=y)
            v=call('check_placement',**p)
            original=call('check_placement',driver=old,**p)
            assert {k:w for k,w in v.items() if k!='relative_geometry'}==original
            assert v['dispatch_authorization'] is None and not v['executed']
            assert (v['relative_geometry']['nominal_axis_scope']['base_xy_excess_m'][0]>0)==(x>.5)
            assert initial==state()
            points.append(dict(frame='base_xy',x_m=x,y_m=y))
        grouped=call('placement_probes',snapshot_id=held,points=points)
        assert [r['nominal_clear'] for r in grouped['rows']]==[False,True]
        assert all('nominal_axis_scope' in r['relative_geometry'] for r in grouped['rows'])
        assert state()==initial
    place=s.dispatch('place_on_support',snapshot_id=held,after_operation=1,x_m=.28,y_m=-.2)
    print('developer place',place['status'],s.d.time,flush=True)
    assert len(s.ops)==2
finally:
    s.close()
    save()
