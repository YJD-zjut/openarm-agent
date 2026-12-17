"""Offline FK path binding. Does not validate collision, provenance or execution."""
import hashlib
import json
import numpy as np
from scipy.spatial.transform import Rotation


def bind(proposal, joint_names, expected_joint_names, actual_q, path, fk, *, position_tol_m, angle_tol_rad):
    if proposal.get('status') != 'proposal_only' or proposal.get('execution_authorized') is not False:
        raise ValueError('invalid_proposal')
    proposal_body=dict(proposal)
    proposal_hash=proposal_body.pop('digest', None)
    if proposal_hash != hashlib.sha256(json.dumps(proposal_body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest():
        raise ValueError('proposal_changed')
    if not isinstance(joint_names, (list, tuple)) or len(joint_names) != 7 or len(set(joint_names)) != 7 or not all(isinstance(n, str) and n for n in joint_names):
        raise ValueError('invalid_joint_names')
    if list(joint_names) != list(expected_joint_names):
        raise ValueError('joint_order_mismatch')
    q=np.asarray(actual_q,dtype=float)
    path=np.asarray(path,dtype=float)
    if q.shape != (7,) or path.ndim != 2 or path.shape[1] != 7 or len(path)<2 or not np.isfinite(path).all() or not np.isfinite(q).all():
        raise ValueError('invalid_path')
    if not np.array_equal(path[0],q):
        raise ValueError('start_mismatch')
    if not (0 < position_tol_m <= .0001 and 0 < angle_tol_rad <= .000625):
        raise ValueError('invalid_audit_tolerance')
    x,rot=fk(path[-1])
    intent=proposal['intent']
    pos=float(np.linalg.norm(np.asarray(x)-intent['xyz']))
    ang=float((rot*Rotation.from_quat(intent['quat']).inv()).magnitude())
    if not np.isfinite([pos,ang]).all() or pos>position_tol_m or ang>angle_tol_rad:
        raise ValueError('endpoint_mismatch')
    body=dict(proposal_digest=proposal['digest'],joint_names=list(joint_names),q0=q.tolist(),path=path.tolist(),position_error_m=pos,angle_error_rad=ang,source='offline_oracle_diagnostic', collision='unknown',execution_authorized=False)
    digest=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    return dict(body,digest=digest)
