"""Offline path proposal binding. No execution, safety authorization or planner access."""
from copy import deepcopy
from hashlib import sha256
import json
import math


def _hash(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def prepare(intent, confirmed_state, waypoints, scene):
    if confirmed_state.get('status') != 'confirmed' or confirmed_state.get('locked') is not False:
        raise ValueError('unconfirmed_or_locked_state')
    if not confirmed_state.get('id') or not scene.get('id'):
        raise ValueError('missing_identity')
    if intent.get('kind') != 'tcp_goal' or intent.get('frame') != 'world_m':
        raise ValueError('explicit_tcp_goal_required')
    def point(x):
        if not isinstance(x, (list, tuple)) or len(x) != 3 or any(type(v) not in (int, float) or not math.isfinite(v) for v in x):
            raise ValueError('invalid_point')
        return list(x)
    q = intent.get('quat')
    if not isinstance(q, (list, tuple)) or len(q) != 4 or any(type(v) not in (int, float) or not math.isfinite(v) for v in q) or abs(sum(v*v for v in q) - 1.0) > 1e-6:
        raise ValueError('invalid_orientation')
    goal = point(intent['xyz'])
    points = [point(x) for x in waypoints]
    if not points or points[-1] != goal:
        raise ValueError('goal_mismatch')
    if scene.get('source') != 'rgbd' or scene.get('state_id') != confirmed_state['id']:
        raise ValueError('invalid_scene_provenance')
    out = dict(intent=deepcopy(intent), state_id=confirmed_state['id'], scene=deepcopy(scene), waypoints=points,
               status='proposal_only', coverage='unknown', execution_authorized=False)
    return dict(out, digest=_hash(out))


def recheck(proposal, state, scene):
    original = deepcopy(proposal)
    digest = original.pop('digest')
    if digest != _hash(original):
        raise ValueError('proposal_changed')
    if state.get('status') != 'confirmed' or state.get('locked') is not False or state.get('id') != proposal['state_id']:
        raise ValueError('stale_or_unknown_state')
    if scene != proposal['scene']:
        raise ValueError('scene_changed')
    return 'proposal_valid_only'
