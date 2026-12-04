"""Fixed sealed observations only. No caller paths and no historical action answers."""
import base64
from copy import deepcopy
import json
import hashlib
from pathlib import Path
import zlib

from mcp import types
from .errors import AdapterError
from .observation_decode import decode_observation
from .snapshot_store import public_snapshot

BASE = Path(__file__).resolve().parents[4] / 'baselines/20261130_agent_grasp_lift_v1/snapshot/project/results/agent_restart_20261130_1796009473715929446'
CASES = {
    'strategy_observation': ('strategy_decision', 'local', {'local_target_visible': True}),
    'post_open_observation': ('after_agent_open', 'local', {'local_target_visible': True}),
    'unobserved': ('initial_observation', 'global', {}),
    'target_identified': ('initial_observation', 'local', {'local_target_visible': True}),
    # Geometry was explicitly marked unverified. Do not promote historical plan
    # review to current geometry readiness or a new motion authorization.
    'preparation_recorded': ('pre_execution_refresh', 'prepared', {'path_reviewed': True}),
    'grasp_uncertain': ('after_completed_closure', 'closed', {'grasp_candidate': True}),
    'lift_verified': ('after_lift_30mm', 'verified', {'grasp_confirmed': True}),
}


def preload_replay():
    # NumPy is used solely for allow_pickle=False sealed .npy decoding; load before
    # the audit hook, which still blocks all execution and general networking.
    import numpy
    return numpy


class ReplayReader:
    def __init__(self, store):
        self.store = store
        self.np = preload_replay()

    def call(self, args):
        if type(args) is not dict or set(args) != {'case_id'} or type(args.get('case_id')) is not str or args['case_id'] not in CASES:
            raise AdapterError('invalid_replay_case', 'Expected one fixed historical case identifier.')
        case = args['case_id']; folder, phase, facts = CASES[case]
        frames = {}
        for camera in ('d415', 'd435'):
            directory = BASE / folder
            if not (directory / f'{camera}.json').exists():
                continue
            payload = json.loads((directory / f'{camera}.json').read_text())
            payload['image']['data_base64'] = base64.b64encode((directory / f'{camera}.jpg').read_bytes()).decode()
            depth = self.np.load(directory / f'{camera}_depth.npy', allow_pickle=False)
            intr = payload['rgbd']['intrinsics']
            if depth.shape != (intr['height'], intr['width']) or depth.dtype.kind != 'f':
                raise AdapterError('invalid_replay_depth', 'Unexpected sealed depth shape or dtype.')
            payload['depth_m_f32le_zlib_base64'] = base64.b64encode(zlib.compress(depth.astype('<f4').tobytes())).decode()
            frame = decode_observation(payload, camera, source='replay', route=None)
            frame['sealed_source_files'] = {str((directory / name).relative_to(BASE)): hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in (f'{camera}.json', f'{camera}.jpg', f'{camera}_depth.npy')}
            frame['historical'] = True
            frame['replay_case_id'] = case
            frame['task_context'] = {'phase': phase, 'evidence': deepcopy(facts),
                'provenance': str(directory.relative_to(BASE)), 'case_id': case,
                'warning': 'Historical task context, not current hardware state or execution authorization.'}
            frames[camera] = frame
        sid = self.store.put(frames)
        snap = public_snapshot(self.store.get(sid))
        snap.update(source='replay', valid=all(f['valid'] for f in frames.values()),
                    historical=True, status='complete' if all(f['status']=='complete' for f in frames.values()) else 'partial', execution_authorized=False, image_content_order=list(frames), missing_cameras=[c for c in ('d415', 'd435') if c not in frames])
        return snap, [types.ImageContent(type='image', mime_type='image/jpeg',
            data=base64.b64encode(frames[c]['image_bytes']).decode()) for c in frames]


def tool_schema():
    return {'type': 'object', 'properties': {'case_id': {'type': 'string', 'enum': list(CASES)}},
            'required': ['case_id'], 'additionalProperties': False}
