"""FM-01 A07 recorded D415 query. FK/IK and collision sampling, never mj_step."""
from collections import Counter
from model import WS, read, make, pose
from plan import fk, Rot
from rua_g.geometry import box_query, inspect, mj, np
from general09 import Body
if not __debug__:
    raise RuntimeError('assertions required')

root=WS/'FM-01'
p=root/'runs'/read(root/'ledger.json')['A07']['folder']
sid='1256a3e134ae47b797e5c31179b5479e'
patch=read(p/(sid+'.surfaces.json'))['d415'][1]
measurement=read(p/(sid+'.body.json'))['measurement']
assert measurement['state_id']==sid
t=pose(measurement['tcp_m'],Rot.from_quat(measurement['quat_xyzw']).as_matrix())
offset=[0,0,.0134202646484]
cfg=dict(contact_center=dict(translation_tcp_m=offset,source='urdf_derived'),
         object_height_m=patch['height'],pregrasp_clearance_above_top_m=.05,lift_distance_m=.08)
rows,meta=box_query(patch,t,config=cfg)
assert not meta['verified']
assert all(not r['execution_authorized'] and r['opening_check']=='unknown' for r in rows)
print('D415',sid,'index 1',patch['span'],patch['height'],patch['yaw'])
print('legacy yaw',Body.orientations(None,patch))
print('read-only family',Counter(r['strategy'] for r in rows))
m=make(read(p/'config.json'))
d=mj.MjData(m)
physics=np.load(p/'physics.npz')
index=int(np.argmin(abs(physics['time']-measurement['time_s'])))
d.qpos[:]=physics['qpos'][index]
mj.mj_kinematics(m,d)
q=d.qpos.copy()
print('separate offline seed dt',physics['time'][index]-measurement['time_s'])
def query(*args):
    return inspect(m,q,cfg,*args)
def outcome(r):
    if not r['solution_found']:return 'not_solved'
    return 'conflict' if r['sampled_conflicts'] else 'sampled_clear'
counts=Counter()
for row in rows:
    R=np.array(row['rotation_base_tcp'])
    c=row['contact_centers_base_m']['grasp']
    for args in [(c,), (c,R[:,1]),(c,R[:,1],R[:,2])]:
        r=query(*args)
        counts[row['strategy'],r['mode'],outcome(r)]+=1
        assert r['dispatchable'] is False
print('static endpoint interpolation only, duplicates retained',sorted(counts.items()))
for delta in (0,.05,-.05):
    test=mj.MjData(m)
    test.qpos[:]=q
    test.qpos[15]+=delta
    mj.mj_kinematics(m,test)
    T=fk(test)
    c=T[:3,3]+T[:3,:3]@offset
    r=query(c,T[:3,1],T[:3,2])
    assert r['solution_found'] and r['error_m'] < .0001
    print('FK recovery',delta,outcome(r),r['error_m'])
assert not query([10,10,10])['solution_found']
assert np.array_equal(q,d.qpos)
