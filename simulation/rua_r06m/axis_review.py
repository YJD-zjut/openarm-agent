"""Offline, compare E04 placement returns to simultaneous measured pose, not a new action."""
import json, os, math
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from scipy.spatial.transform import Rotation
from .space import AxisSpace, RadialSpace
from .axis_scope import axis_scope

out=Path(os.environ['R04_OUTPUT'])
root=Path.home()/'evorua-r06-i03-fixed/simulation/runs/50196b19cf954b949147f46382f3b97b'
client=json.loads((out.parent/'I01-R06LOCAL4B/matched.json').read_bytes())['items']
def read(f):return json.loads((root/f).read_bytes())
rows=[]
for turn in range(96):
    answer=read(f'{turn}.response.json')
    next_packet=read(f'{turn+1}.response.json')
    delivery=client[next_packet['client_request_id']]
    assert delivery['turn']==turn+1
    wire=read(f'{turn+1}.request.json')
    for c in answer['choices'][0]['message'].get('tool_calls',[]):
        if c['function']['name']!='check_placement':continue
        m,=[x for x in wire['messages'] if x.get('tool_call_id')==c['id']]
        v=json.loads(m['content'])
        if 'error' in v:
            print(turn,v['error'])
            continue
        g=v['geometry']
        args=json.loads(c['function']['arguments'])
        assert [args['x_m'],args['y_m']]==g['requested_xy']
        assert v['snapshot_id']==args['snapshot_id'] and not v['executed'] and v['dispatch_authorization'] is None
        b=read(v['snapshot_id']+'.body.json')['measurement']
        assert b['frame']==g['frame']=='base' and b['time_s']==v['sim_s']
        np.testing.assert_allclose(b['tcp_m'],g['current_tcp'],atol=1e-10,rtol=0)
        T=np.eye(4)
        T[:3,:3]=Rotation.from_quat(b['quat_xyzw']).as_matrix()
        T[:3,3]=b['tcp_m']
        offset=T[:3,:3]@g['wrist_axis_point_in_tcp']
        lever=math.hypot(*offset[:2])
        delta=np.subtract(g['requested_xy'],g['shoulder_axis_point'][:2])
        expected=[math.hypot(np.linalg.norm(delta)-lever,z+offset[2]-g['shoulder_axis_point'][2])
                  for z in g['high_low_tcp_z']]
        np.testing.assert_allclose(expected,g['high_low_min_wrist_distance'],atol=1e-10,rtol=0)
        sim=SimpleNamespace(d=None)
        with patch('rua_r06m.space.fk',return_value=T):
            old=RadialSpace.descriptor(None,sim)(v)
            new=AxisSpace.descriptor(object.__new__(AxisSpace),sim)(v)
        a=new['relative_geometry'].pop('nominal_axis_scope')
        assert new==old and 'relative_geometry' not in v
        rows.append(dict(turn=turn,id=c['id'],snapshot=v['snapshot_id'],operation=v['operation_number'],
                         t=v['sim_s'],next_response=delivery['terminal'],xy=g['requested_xy'],
                         excess=a['base_xy_excess_m'],distances=expected,
                         stages=dict(Counter(q['result'] for q in v['checks'])),route=v['nominal_route_found']))
assert len({x['id'] for x in rows})==len(rows)
# Synthetic projected points on true chain-length sphere, random offsets/yaws.
rng=np.random.default_rng(17)
for i in range(1000):
    r=rng.normal(size=3)
    w=rng.uniform(-.2,.2,3)
    s=rng.normal(size=3)
    tcp=s+r/np.linalg.norm(r)*.43-Rotation.from_euler('z',rng.uniform(-math.pi,math.pi)).apply(w)
    sample=dict(g,requested_xy=tcp[:2],shoulder_axis_point=s,base_wrist_offset_m=w,
                high_low_tcp_z=[tcp[2],tcp[2]],shoulder_to_wrist_upper_bound=.43)
    assert max(axis_scope(sample)['base_xy_excess_m'])<=1e-12
for bad in [dict(frame='tcp'),dict(units='mm'),dict(requested_xy=[False,0]),dict(base_wrist_offset_m=[0,0,float('nan')])]:
    assert axis_scope(dict(sample,**bad)) is None
(out/'cases.json').write_text(json.dumps(rows,indent=2))
print('count',len(rows),'routes',sum(x['route'] for x in rows))
print(Counter((x['snapshot'],x['excess'][0]>0,x['excess'][1]>0,x['next_response']) for x in rows))
print(rows[-1])
