"""R04-I00 read side. No authorization, classification or command dispatch."""
from pathlib import Path
import hashlib, io, time
import numpy as np


def tap(path, run, *, received_ns=None):
    data = Path(path).read_bytes()
    ref = 'sha256:' + hashlib.sha256(data).hexdigest()
    with np.load(io.BytesIO(data), allow_pickle=False) as z:
        capture = int(z['capture_ns'])
        if received_ns is not None and received_ns < capture:
            raise ValueError('different clock or invalid order')
        views = {}
        for key in ('agentview', 'robot0_eye_in_hand'):
            rgb, depth, K, T = (z[key+s] for s in ('', '_z', '_K', '_T'))
            if (rgb.shape != depth.shape+(3,) or K.shape != (3,3) or T.shape != (4,4)
                    or not np.isfinite(T).all() or not np.isfinite(K).all()):
                raise ValueError('inconsistent frame')
            views[key] = dict(rgb=key, depth=key+'_z', K=key+'_K', T=key+'_T')
        return dict(run=run, body='Panda', evidence=ref, step=int(z['step']),
                    sim_s=float(z['time']), capture_ns=capture, received_ns=received_ns,
                    views=views, state={k:z[k].tolist() for k in ('eef','quat','jaw')})


def read_live(path, run):
    # First successful consumer read, not the producer's publish time.
    packet = tap(path, run)
    now = time.monotonic_ns()
    if now < packet['capture_ns']:
        raise ValueError('not same monotonic clock')
    return dict(packet, received_ns=now)


def review(pending, observed, changes):
    """changes maps evidence-backed fact names to changed/stable/unknown.
    Caller supplies already associated, same-clock observations. No approval."""
    if pending['status'] != 'pending':
        return 'preserve_record'
    if any(observed[k] != pending[k] for k in ('run','body')):
        return 'unrelated'
    if any(type(e.get('capture_ns')) is not int or e['capture_ns'] <= 0
           for e in (observed,pending)):
        return 'unknown'
    if observed['capture_ns'] <= pending['capture_ns']:
        return 'not_newer'
    if not observed.get('evidence') or not pending.get('depends'):
        return 'unknown'
    # Evidence is the hash of the packet INCLUDING the hardware timestamp.
    # Same bytes with two acquisition times cannot establish a change.
    if observed['evidence'] == pending.get('evidence'):
        return 'unknown'
    values = [changes.get(key) for key in pending['depends']]
    if 'changed' in values:
        return 'reconsider'
    return 'consistent' if all(v == 'stable' for v in values) else 'unknown'
