"""Canonical object identity and acknowledged MoveIt scene transactions.

No hardware execution, collision exemptions, perception thresholds or retries.
Backend contract: read() -> full PlanningScene dict; apply(diff) -> bool.
"""
from copy import deepcopy
import json
from pathlib import Path
import numpy as np


def transform(value):
    t = np.asarray(value, dtype=float)
    if (t.shape != (4, 4) or not np.isfinite(t).all()
            or not np.allclose(t[3], [0, 0, 0, 1])
            or not np.allclose(t[:3, :3].T @ t[:3, :3], np.eye(3))
            or not np.isclose(np.linalg.det(t[:3, :3]), 1)):
        raise ValueError('invalid_SE3')
    return t


def pose(t):
    from scipy.spatial.transform import Rotation
    t = transform(t)
    return {'position': dict(zip('xyz', t[:3, 3].tolist())),
            'orientation': dict(zip('xyzw', Rotation.from_matrix(t[:3, :3]).as_quat().tolist()))}


def canonical_poses(value):
    """q and -q encode the same rotation; canonicalize without new tolerances."""
    if isinstance(value, dict):
        result = {k: canonical_poses(v) for k, v in value.items()}
        if set(result) == {'x', 'y', 'z', 'w'}:
            q = np.array([result[k] for k in 'xyzw'], dtype=float)
            if q[np.argmax(abs(q))] < 0:
                result = {k: -result[k] for k in result}
        return result
    if isinstance(value, list): return [canonical_poses(v) for v in value]
    return value


def geometry(obj):
    """Ignore transport timestamps/ADD flag; retain all collision geometry."""
    obj = deepcopy(obj)
    obj.pop('operation', None)
    obj.setdefault('pose', pose(np.eye(4)))
    if obj.get('type') == {'key': '', 'db': ''}: obj.pop('type')
    for primitive in obj.get('primitives', []):
        if primitive.get('polygon') == {'points': []}: primitive.pop('polygon')
    obj.get('header', {}).pop('stamp', None)
    # ROS adds empty sequence fields on deserialization.
    return canonical_poses({k: v for k, v in obj.items() if v != []})


def attachment_geometry(a):
    return {'link_name': a['link_name'], 'object': geometry(a['object']),
            'touch_links': sorted(a.get('touch_links', []))}


def equivalent(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equivalent(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equivalent(x, y) for x, y in zip(a, b))
    if isinstance(a, (float, int)) and isinstance(b, (float, int)):
        return bool(np.isclose(a, b, rtol=1e-10, atol=1e-12))
    return a == b


class SceneManager:
    def __init__(self, backend, state_path, protected, *, aliases=None):
        self.backend, self.path = backend, Path(state_path)
        self.protected = deepcopy(protected)
        self.aliases = dict(aliases or {})
        self.records = json.loads(self.path.read_text()) if self.path.exists() else {}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.pending')
        tmp.write_text(json.dumps(self.records, indent=2))
        tmp.replace(self.path)

    def _objects(self, scene):
        world = scene.get('world', {}).get('collision_objects', [])
        attached = scene.get('robot_state', {}).get('attached_collision_objects', [])
        ids = [o['id'] for o in world] + [a['object']['id'] for a in attached]
        canonical = [self.aliases.get(oid, oid) for oid in ids]
        if len(canonical) != len(set(canonical)):
            raise RuntimeError('duplicate_world_or_attached_identity')
        if any(oid in self.aliases for oid in ids):
            raise RuntimeError('legacy_alias_requires_explicit_reconciliation')
        return {o['id']: o for o in world}, {a['object']['id']: a for a in attached}

    def _check_protected(self, scene):
        w, a = self._objects(scene)
        for oid, expected in self.protected.items():
            actual = w.get(oid) if expected['location'] == 'world' else a.get(oid)
            content = geometry(actual) if expected['location'] == 'world' and actual else attachment_geometry(actual) if actual else None
            wanted = geometry(expected['value']) if expected['location'] == 'world' else attachment_geometry(expected['value'])
            if content is None or not equivalent(content, wanted):
                raise RuntimeError('protected_scene_mismatch:' + oid)

    def _commit(self, oid, diff, location, expected, record):
        if oid in self.protected:
            raise ValueError('protected_object')
        self._check_protected(self.backend.read())
        # Persist intent before a service whose outcome may be unknown on timeout.
        previous = deepcopy(self.records.get(oid))
        self.records[oid] = {'state': 'RECONCILE_REQUIRED', 'previous': previous,
                             'intended': record}
        self._save()
        applied=self.backend.apply(diff)
        if not applied:
            # MoveIt may report rejection after partially applying a diff.
            # Existing exact read-only reconciliation validates intended
            # geometry, identity and protected objects; never reapply blindly.
            try:
                return self.reconcile(oid)
            except RuntimeError as error:
                raise RuntimeError('apply_scene_rejected') from error
        scene = self.backend.read()
        self._check_protected(scene)
        w, a = self._objects(scene)
        actual = w.get(oid) if location == 'world' else a.get(oid)
        if location == 'absent':
            valid = oid not in w and oid not in a
        elif location == 'world':
            valid = actual is not None and equivalent(geometry(actual), geometry(expected))
        else:
            valid = actual is not None and equivalent(attachment_geometry(actual), attachment_geometry(expected))
        if not valid:
            raise RuntimeError('scene_readback_mismatch:' + oid)
        self.records[oid] = record
        self._save()
        return deepcopy(record)

    def reconcile(self, oid):
        """Resolve an uncertain service outcome by READ ONLY exact geometry check."""
        pending = self.records[oid]
        if pending['state'] != 'RECONCILE_REQUIRED':
            raise ValueError('no_pending_scene_transaction')
        scene = self.backend.read()
        self._check_protected(scene)
        world, attached = self._objects(scene)
        intended = pending['intended']
        state = intended['state']
        if state == 'WORLD':
            valid = oid in world and oid not in attached and equivalent(geometry(world[oid]), geometry(intended['object']))
        elif state == 'ATTACHED':
            valid = oid in attached and oid not in world and equivalent(attachment_geometry(attached[oid]), attachment_geometry(intended['attachment']))
        elif state == 'REMOVED':
            valid = oid not in world and oid not in attached
        else:
            raise ValueError('unsupported_pending_scene_state')
        if not valid:
            raise RuntimeError('scene_still_requires_reconciliation')
        self.records[oid] = intended
        self._save()
        return deepcopy(intended)

    def update_world(self, obj, *, revision):
        oid = obj['id']
        if not revision:
            raise ValueError('observation_revision_required')
        if oid in self.records and self.records[oid]['state'] not in ('WORLD', 'REMOVED'):
            raise ValueError('object_not_world')
        _, attached = self._objects(self.backend.read())
        if oid in attached:
            raise ValueError('object_already_attached')
        obj = deepcopy(obj); obj['operation'] = 0
        return self._commit(oid, {'is_diff': True, 'world': {'collision_objects': [obj]}},
                            'world', obj, {'state': 'WORLD', 'object': obj, 'revision': revision})

    def grasp_candidate(self, oid, base_tcp, base_object, *, evidence_revision):
        r = self.records[oid]
        if r['state'] != 'WORLD' or evidence_revision != r['revision']:
            raise ValueError('candidate_revision_or_state_mismatch')
        r.update(state='GRASP_CANDIDATE', tcp_object=(np.linalg.inv(transform(base_tcp)) @ transform(base_object)).tolist())
        self._save()
        return deepcopy(r)

    def attach(self, oid, *, grasp_confirmed, evidence_revision, link_name, touch_links):
        if grasp_confirmed is not True:raise ValueError('observe_grasp_before_attach')
        return self._attach_geometry(oid,evidence_revision=evidence_revision,link_name=link_name,touch_links=touch_links,confirmed=True)

    def attach_candidate(self, oid, *, evidence_revision, link_name, contact_candidate, geometry_supported, touch_links=()):
        """Planning hypothesis only; never certifies physical grasp success."""
        if contact_candidate is not True or geometry_supported is not True:
            raise ValueError('candidate_carry_evidence_required')
        allowed={'openarm_right_left_finger','openarm_right_right_finger'}
        if set(touch_links)-allowed:raise ValueError('candidate_touch_links_must_be_opposing_fingers_only')
        return self._attach_geometry(oid,evidence_revision=evidence_revision,link_name=link_name,touch_links=touch_links,confirmed=False)

    def _attach_geometry(self, oid, *, evidence_revision, link_name, touch_links, confirmed):
        r = deepcopy(self.records[oid])
        if r['state'] != 'GRASP_CANDIDATE' or not evidence_revision:
            raise ValueError('observe_grasp_before_attach')
        obj = deepcopy(r['object'])
        obj['header'] = {'frame_id': link_name}
        obj['pose'] = pose(r['tcp_object'])
        attached = {'link_name': link_name, 'object': obj, 'touch_links': list(touch_links),
                    'detach_posture': {'header': {'stamp': {'sec': 0, 'nanosec': 0}, 'frame_id': ''}, 'joint_names': [], 'points': []}, 'weight': 0.0}
        diff = {'is_diff': True, 'world': {'collision_objects': [{'id': oid, 'operation': 1}]},
                'robot_state': {'is_diff': True, 'attached_collision_objects': [attached]}}
        r.update(state='ATTACHED', attachment=attached, grasp_evidence_revision=evidence_revision,
                 grasp_confirmed=confirmed,attachment_evidence_status='confirmed' if confirmed else 'candidate_planning_hypothesis')
        return self._commit(oid, diff, 'attached', attached, r)

    def release_candidate(self, oid):
        r = self.records[oid]
        if r['state'] != 'ATTACHED':
            raise ValueError('object_not_attached')
        r['state'] = 'RELEASE_CANDIDATE'; self._save()

    def confirm_release(self, oid, observed_object, *, evidence_revision, released, in_region):
        r = deepcopy(self.records[oid])
        if (r['state'] != 'RELEASE_CANDIDATE' or released is not True
                or in_region is not True or not evidence_revision or observed_object['id'] != oid):
            raise ValueError('observe_release_before_detach')
        obj = deepcopy(observed_object); obj['operation'] = 0
        removal = {'link_name': r['attachment']['link_name'], 'object': {'id': oid, 'operation': 1}}
        diff = {'is_diff': True, 'robot_state': {'is_diff': True, 'attached_collision_objects': [removal]},
                'world': {'collision_objects': [obj]}}
        return self._commit(oid, diff, 'world', obj,
                            {'state': 'WORLD', 'object': obj, 'revision': evidence_revision})

    def remove_world(self, oid):
        if self.records[oid]['state'] != 'WORLD':
            raise ValueError('cannot_remove_held_or_uncertain_object')
        return self._commit(oid, {'is_diff': True, 'world': {'collision_objects': [{'id': oid, 'operation': 1}]}},
                            'absent', None, {'state': 'REMOVED'})
