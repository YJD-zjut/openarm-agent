"""Cold-start verification of the two commissioned MoveIt objects. No motion APIs."""
from copy import deepcopy
from hashlib import sha256
import json
import fcntl
from pathlib import Path
from uuid import uuid4
import time

from .manager import SceneManager, equivalent, geometry, attachment_geometry

ROOT = Path(__file__).resolve().parents[2]
CONFIG_SHA = 'f1037e6e3440f92d09402d42ce8b36195b4f4722fb83941edabda7d76b0a7813'


def load_protected(root=ROOT):
    raw = (root/'config/scene/measured_20261130.json').read_bytes()
    if sha256(raw).hexdigest() != CONFIG_SHA:
        raise ValueError('unapproved_protected_config')
    config = json.loads(raw)
    for key in ('robot_model', 'source'):
        if sha256((root/config[key]).read_bytes()).hexdigest() != config[key+'_sha256']:
            raise ValueError('protected_source_mismatch:'+key)
    return config['protected']


def inspect_scene(manager, scene):
    if scene.get('is_diff') is not False or scene.get('robot_model_name') != 'openarm':
        raise ValueError('full_openarm_scene_required')
    for key in ('world','robot_state','allowed_collision_matrix'):
        if not isinstance(scene.get(key),dict):
            raise ValueError('missing_scene_component:'+key)
    if 'collision_objects' not in scene['world'] or 'attached_collision_objects' not in scene['robot_state']:
        raise ValueError('incomplete_scene_objects')
    acm = scene['allowed_collision_matrix']
    names = acm.get('entry_names',[])
    if ('openarm_right_hand' not in names or len(names)!=len(set(names))
            or len(acm.get('entry_values',[]))!=len(names)
            or any(len(row['enabled'])!=len(names) for row in acm['entry_values'])):
        raise ValueError('incomplete_collision_matrix')
    world, attached = manager._objects(scene)
    present = set(world) | set(attached)
    for oid, spec in manager.protected.items():
        if oid in present:
            SceneManager(manager.backend, manager.path, {oid:spec})._check_protected(scene)
    return sorted(manager.protected.keys()-present)


def signature(manager, scene):
    world, attached = manager._objects(scene)
    return dict(world={k:geometry(v) for k,v in world.items() if k not in manager.protected},
                attached={k:attachment_geometry(v) for k,v in attached.items() if k not in manager.protected},
                acm=scene['allowed_collision_matrix'],padding=scene.get('link_padding'),
                scaling=scene.get('link_scale'),octomap=scene['world'].get('octomap',{}).get('octomap'))


def record(path, value):
    with path.open('x') as f:
        json.dump(value,f,allow_nan=False,indent=2)


def verify(backend, runtime, *, restore=False):
    """One ADD-only diff at most. A doubtful outcome leaves an interlock for review."""
    if not restore:
        return _verify(backend, runtime, restore=False)
    attempts = Path(runtime)/'attempts'
    attempts.mkdir(parents=True,exist_ok=True)
    with (attempts/'scene.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('scene_in_use') from exc
        return _verify(backend, runtime, restore=True)


def _verify(backend, runtime, *, restore):
    protected = load_protected()
    directory = Path(runtime)/'protected_scene'/uuid4().hex
    directory.mkdir(parents=True,mode=0o700)
    manager = SceneManager(backend,directory/'scene_state.json',protected)
    attempts = Path(runtime)/'attempts'
    marker = attempts/'scene_maintenance.json'
    result = dict(directory=str(directory),started_ns=time.time_ns(),restore_requested=restore,
                  config_sha256=CONFIG_SHA,apply_attempted=False,
                  status='blocked',execution_authorized=False)
    owned = False
    try:
        if restore:
            attempts.mkdir(exist_ok=True)
            if marker.exists():
                raise RuntimeError('scene_maintenance_pending')
            record(marker,dict(directory=str(directory)))
            owned = True
            if (attempts/'active.json').exists():
                raise RuntimeError('active_or_uncertain_operation')
        before = backend.read(planning_context=True)
        record(directory/'before.json', before)
        missing = inspect_scene(manager,before)
        result['missing_before'] = missing
        if not missing:
            manager._check_protected(before)
            result['status'] = 'verified'
        elif not restore:
            result['status'] = 'missing'
        else:
            initial = signature(manager,before)
            if initial['attached']:
                raise RuntimeError('unexpected_payload_requires_review')
            diff = dict(is_diff=True,world=dict(collision_objects=[]),
                        robot_state=dict(is_diff=True,attached_collision_objects=[]))
            for oid in missing:
                spec = protected[oid]
                target = (diff['world']['collision_objects'] if spec['location']=='world'
                          else diff['robot_state']['attached_collision_objects'])
                target.append(deepcopy(spec['value']))
            record(directory/'intent.json',diff)
            current = backend.read(planning_context=True)
            if inspect_scene(manager,current)!=missing or not equivalent(signature(manager,current),initial):
                raise RuntimeError('scene_changed_before_apply')
            result.update(apply_attempted=True,status='reconcile_required')
            result['acknowledged'] = backend.apply(diff)
            after = backend.read(planning_context=True)
            record(directory/'after.json',after)
            inspect_scene(manager,after)
            manager._check_protected(after)
            if not equivalent(signature(manager,after),initial):
                raise RuntimeError('unrelated_scene_change')
            if result['acknowledged'] is not True:
                raise RuntimeError('apply_not_acknowledged')
            result['status'] = 'restored'
    except Exception as exc:
        result['error'] = str(exc)
    finally:
        result['finished_ns'] = time.time_ns()
        result['maintenance_pending'] = marker.exists() and (
            not owned or result['status']=='reconcile_required')
        record(directory/'result.json',result)
        if owned and not result['maintenance_pending']:
            marker.unlink()
    return result
