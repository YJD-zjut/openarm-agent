"""Read-only OF381. Bound the gap at the rejected explicit release.

The geometric lower bound and contacts are for independent analysis only.
No live controller, command or inferred replay of the omitted release.
"""
from pathlib import Path
import gzip,io,json
import numpy as np
from model import axes,half,table,make
from plan import mj,contact_name,PADS
from rua_r08m.foundation.balance import one
from rua_r08m.foundation.plane import offset
from .gap_audit import records
from .area_probe import fact
from .cell_view import exact


def check(tag='381'):
    h,d,get=records(tag)
    ops=json.loads(get('operations.json'))
    events=json.loads(get('events.json'))
    strokes=list(map(json.loads,get('runtime.jsonl').splitlines()))
    c=one([r for r in events['calls'] if r['i']==4])
    image,ref,request=c['result']['components']
    assert [v['tool'] for v in (image,ref,request)]==['get_robot_snapshot','select_contact','execute_robot_action']
    snap=image['result']
    raw=request['result']
    key=request['id']
    action=one([x for x in strokes if x.get('cid')==key and x['event']=='motion_interval'])
    a=action['args']
    assert a['contact_ref']==ref['result']['contact_ref'] and a['snapshot_id']==snap['snapshot_id']
    assert a['gripper_command']=='release' and raw['error']=='reference_only_for_close'
    assert raw['dispatched'] is False and 'attempt_id' not in raw
    t=snap['clock']['sample_s']
    assert t==action['start_s']==action['returned_s']==raw['body_measurement']['sim_time']
    assert 'first_ns' not in action and action.get('attempt') is None
    n=snap['operation_number']
    assert ops[n]['tool']=='place_on_support' and ops[n]['actual_before']['sim_time']==t
    assert ops[n-1]['status']=='stopped' and ops[n-1]['stages']==['carry']
    q=fact(tag,'5.wire')['messages']
    report=one([json.loads(x['content']) for x in q if x.get('tool_call_id')==c['id']])
    assert exact(one([x['result'] for x in report['components'] if x['id']==key]),raw)
    previous=one([x for x in json.loads(get('stages.json')) if x['label']=='close' and x['finished_time']<t])
    plane=previous['plane_reference']
    assert plane['applied']
    T=np.asarray(snap['tcp_pose']['T_base_tcp'])
    basis=offset(T)
    exposed=one([x for x in snap['surfaces']['d415'] if not x['edge']])
    pub=dict(observation=snap['snapshot_id'],tcp_vertical_mm=1000*basis,
             close_tcp_vertical_mm=1000*plane['estimated_offset_m'],
             fk_change_since_close_mm=1000*(basis-plane['estimated_offset_m']),
             current_visible_top_mm=1000*exposed['height'],
             closed_top_estimate_mm=1000*plane['observed_height_m'],
             top_difference_mm=1000*(exposed['height']-plane['observed_height_m']))
    m=make(json.loads(get('config.json')))
    with gzip.GzipFile(fileobj=io.BytesIO(get('solve.jsonl.gz'))) as f:
        solved=one([a for line in f if (a:=json.loads(line))['target']=='block0' and a['solve_s']==t])
    assert solved['run']==h['run'] and solved['frame']=='world'
    pads={m.geom(k).id for k in PADS}
    assert all(x['role']=='hand' for x in solved['contacts'])
    assert {g for c in solved['contacts'] for g in c['geom'] if g in pads}==pads
    target=one([i for i in range(m.ngeom) if contact_name(m,i)=='block0'])
    assert m.geom_type[target]==mj.mjtGeom.mjGEOM_BOX
    normal=axes[:,2]
    size=m.geom_size[target]
    centroid=(solved['xyz_m']-table)@normal-half[2]
    gap=centroid-np.linalg.norm(size)
    assert gap>0
    neighbors=[]
    with np.load(io.BytesIO(get('physics.npz'))) as qs:
        j=np.searchsorted(qs['time'],t)
        for k in (j-1,j):
            s=mj.MjData(m)
            s.qpos[:]=qs['qpos'][k]
            mj.mj_fwdPosition(m,s)
            A=s.geom_xmat[target].reshape(3,3)
            support=(s.geom_xpos[target]-table)@normal-half[2]
            radius=np.abs(normal@A)@size
            neighbors.append(dict(time_s=qs['time'][k],offset_ms=1000*(qs['time'][k]-t),
                                  clearance_mm=1000*(support-radius)))
    return dict(tag=tag,run=h['run'],code=h['code'],turn=4,cid=key,sim_s=t,
        error=raw['error'],dispatched=False,executed_steps=0,next_operation=ops[n]['attempt_id'],
        encoder_optical=pub,independent=dict(two_pads_only=True,center_over_plane_mm=1000*centroid,
            orientation_free_lower_bound_mm=1000*gap,neighboring_recorded_poses=neighbors),
        scope='Snapshot and measurements refer to the paused command boundary. '
              'Same table height differences assume stable grip. Independent box-to-plane '
              'lower bound uses a circumscribed sphere at the actual solve. No release was tested.')


if __name__=='__main__':
    assert __debug__
    print(json.dumps(check(),indent=1,allow_nan=False))
