from copy import deepcopy
from r01_b4_proposal import prepare, recheck

state = dict(id='s1', status='confirmed', locked=False)
scene = dict(id='o1', state_id='s1', source='rgbd')
intent = dict(kind='tcp_goal', frame='world_m', xyz=[0.1, 0.2, 0.3], yaw=0.0, quat=[1., 0., 0., 0.])
p = prepare(intent, state, [[0.1, 0.2, 0.3]], scene)
assert recheck(p, state, scene) == 'proposal_valid_only'
assert not p['execution_authorized'] and p['coverage'] == 'unknown'
for change in ('goal', 'state', 'unknown', 'scene', 'oracle', 'surface', 'mutation', 'orientation'):
    i, s, o, q = deepcopy(intent), deepcopy(state), deepcopy(scene), deepcopy(p)
    if change == 'goal': i['xyz'] = [0, 0, 0]
    if change == 'state': s['id'] = 's2'
    if change == 'unknown': s['status'] = 'unknown'
    if change == 'scene': o['id'] = 'o2'
    if change == 'oracle': o['source'] = 'sim_truth'
    if change == 'surface': i['kind'] = 'surface_point'
    if change == 'orientation': i['quat'] = [0, 0, 0, 0]
    if change == 'mutation': q['waypoints'][0][0] = 3
    try:
        recheck(q, s, o) if change in ('state', 'unknown', 'scene', 'mutation') else prepare(i, s, [[0.1, 0.2, 0.3]], o)
    except ValueError:
        pass
    else:
        raise AssertionError(change)
print('offline proposal binding and negative controls PASS')
