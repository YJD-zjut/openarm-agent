"""Offline static reconstruction of the first A16 transport search, no dynamics."""
import json,os,sys
from pathlib import Path
from unittest.mock import patch

import mujoco as mj
import numpy as np
from backend import Sim,TransportSearchFailure,axes,half,table
from model import make
from plan import Planner,fk
from study import perform
from transport08 import routes

def main(root):
    read=lambda name:json.loads((root/name).read_bytes())
    op=read('operations.json')[1]
    assert root.name=='4c51a835d1ab49c98b7a7f71f49f4da4'
    assert op['tool']=='place_on_support' and op['reason']=='bounded_transport_search_failed'
    events=read('events.json')['calls']
    data=op['actual_before']
    cfg=read('config.json')
    m=make(cfg)
    d=mj.MjData(m)
    d.qpos[:18]=data['joint_state']['position']
    mj.mj_forward(m,d)
    T=fk(d)
    np.testing.assert_allclose(T,data['tcp_pose']['T_base_tcp'],atol=1e-12,rtol=0)
    a=op['intent']
    xy=np.array([a['x_m'],a['y_m']])
    surface=table+axes[:,2]*half[2]
    z=surface[2]-np.dot(axes[:2,2],xy-surface[:2])/axes[2,2]
    preview=json.loads(read('6.response.json')['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
    assert preview['snapshot_id']==events[0]['result']['snapshot_id']
    height=events[1]['result']['surfaces'][preview['view']][preview['index']]['height']
    plan=Planner(m)
    log=[]
    with patch.object(Planner,'check',side_effect=AssertionError('unexpected collision stage')):
        route=routes(m,d,T[:3,:3],xy,z,d.qpos[9:16],plan,log,height,cfg.get('hybrid11'))
    assert route is None and log==read('transport-2.json')
    assert all(x['result']=='transport_ik' for x in log) and len(log)==9
    assert d.time==0
    # Synthetic exception transport through real dispatch/perform, with no call to place.
    s=object.__new__(Sim)
    s.d=d
    s.m=m
    s.cfg={}
    s.snap=a['snapshot_id']
    s.ops=[{}]
    s.stages=[]
    s.plans={}
    s.locked=False
    s.run=root
    with patch.object(s,'place',side_effect=TransportSearchFailure(log)):
        out=perform(s,'place_on_support',a,'D',{})
    assert out['attempt_id']==s.ops[-1]['attempt_id'] and out['operation_number']==2
    assert out['transport_search']['first_failed_check_counts']=={'transport_ik':9}
    assert out['status']=='stopped' and not out['partial'] and not out['halted']
    assert out['refresh_required'] and s.snap is None and not s.stages and d.time==0
    s.snap='negative'
    with patch.object(s,'place',side_effect=ValueError('bounded_transport_search_failed')):
        other=perform(s,'place_on_support',dict(a,after_operation=2,snapshot_id=s.snap),'D',{})
    assert 'transport_search' not in other and other['reason']==op['reason']
    assert 'transport_search' not in events[9]['result']
    audit=dict(run=root.name,original_op=op['attempt_id'],height_m=height,goal_xy=xy.tolist(),
               waypoint_z_m=z+height+.071,original_log=log,synthetic_receipt=out,
               negative_same_text_no_attachment=True,
               scope='Actual fixed FK and routes. No reconstructed contacts, payload, collision tests, or action. Dispatch/perform propagation synthetic only.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(audit,indent=2))
    print(height,z+height+.071,out['transport_search'])

if __name__=='__main__':
    main(Path(sys.argv[1]))
