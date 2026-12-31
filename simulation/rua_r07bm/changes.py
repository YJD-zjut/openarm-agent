"""Measured changes in a sequence of already-allocated RGB-D observations.

No sim or evaluator handles, detector labels, controller writes, clock TTL,
or hard gates. All addresses, negatives and unknowns remain available.
"""
from dataclasses import dataclass
from time import monotonic_ns

import numpy as np

from rua_r07m.handoff import contact_changes


def contrast(first, now):
    """Project the later visible surface into the reference image.

    Use a continuous depth-consistency weight in units of the pixel footprint.
    This ranks *appearance changes at comparable depth*, not object motion,
    identity, visibility behind an occluder or task relevance. No threshold.
    """
    if (first.identity.frame != now.identity.frame or first.identity.camera != now.identity.camera
            or first.identity.source != now.identity.source or first.identity.time_s > now.identity.time_s):
        raise ValueError('different frame, sensor, source or time order')
    a, b = first.view, now.view
    T = np.asarray(a.source['T_base_camera'])
    K = first.K
    h, w = a.valid.shape
    if (b.valid.shape == (h, w) and np.array_equal(K, now.K)
            and np.array_equal(T, b.source['T_base_camera'])):
        # Static camera: identical rays. Avoid a redundant full-frame reprojection.
        old, z, z0 = first.rgb, b.depth, a.depth
        valid = b.valid & a.valid
    else:
        local = (b.xyz - T[:3, 3]) @ T[:3, :3]
        z = local[..., 2]
        valid = b.valid & (z > 0) & np.isfinite(local).all(2)
        with np.errstate(invalid='ignore', divide='ignore'):
            x = np.rint(K[0, 0] * local[..., 0] / z + K[0, 2])
            y = np.rint(K[1, 1] * local[..., 1] / z + K[1, 2])
        valid &= (x >= 0) & (x < w) & (y >= 0) & (y < h)
        u, v = np.where(valid, x, 0).astype(int), np.where(valid, y, 0).astype(int)
        old, z0 = first.rgb[v, u], a.depth[v, u]
        valid &= a.valid[v, u]
    scale = np.sqrt(K[0, 0] * K[1, 1])
    err = np.zeros_like(z, dtype=np.float32)
    np.divide((z-z0)*scale, z, out=err, where=valid)
    weights = valid / (1. + err * err)
    # Remove achromatic additive brightness changes without using a target hue.
    d = now.rgb.astype(np.float32) - old
    energy = np.ptp(d, axis=2) * weights
    return dict(overlap_pixels=int(valid.sum()), effective_overlap_px=float(weights.sum()),
                mean_change=float(energy.mean()) if valid.any() else None), energy, weights


@dataclass(frozen=True)
class Sample:
    start: int
    end: int
    time_s: float
    state_id: str
    evidence: str
    camera_revision: int | None
    camera_evidence: str | None
    contacts: object
    overlap: dict | None


class Timeline:
    """One camera, bound run, subscription and owner. Keep a directory, not RGB copies."""
    def __init__(self, scope, camera):
        self.scope = scope
        self.camera = camera
        self.rows = []
        self.gaps = []
        self.initial = self.peak = None
        self.index_ns = 0

    def _compare(self, revision, obs):
        return contrast(self.initial, obs)[0]

    def add(self, src, obs):
        before = monotonic_ns()
        if (src['run'], src['reference']) != self.scope:
            raise ValueError('foreign run or subscription')
        revisions = sorted(v['revision'] for v in src['views'].values())
        if not revisions or len(revisions) != len(set(revisions)):
            raise ValueError('missing or reused native revision')
        first, last = revisions[0], revisions[-1]
        if not all(type(r) is int and r > 0 for r in revisions) or last != src['step']:
            raise ValueError('invalid native revisions')
        if self.rows and (first <= self.rows[-1].end or src['sim_s'] < self.rows[-1].time_s):
            raise ValueError('old native publication')
        view = src['views'].get(self.camera)
        stats = None
        if view is not None:
            if (obs is None or obs.identity.camera != self.camera or obs.body != src['state']
                    or obs.identity.time_s != src['sim_s']):
                raise ValueError('wrong exposure')
            if self.initial is None:
                self.initial = obs
            stats = self._compare(view['revision'], obs)
        elif obs is not None:
            raise ValueError('missing source')
        row = Sample(first, last, src['sim_s'], src['state']['state_id'], src['evidence'],
                     view and view['revision'], view and view['evidence'],
                     src['state'].get('finger_contacts'), stats)
        # Two cameras can share a measured state but each has its own
        # revision. Do not hide a lost publication inside such a pair.
        prev = self.rows[-1].end if self.rows else 0
        for revision in revisions:
            if revision > prev + 1:
                self.gaps.append((prev+1, revision-1))
            prev = revision
        self.rows.append(row)
        if stats and stats['mean_change'] is not None and (
                self.peak is None or stats['mean_change'] > self.peak.overlap['mean_change']):
            self.peak = row
        self.index_ns += monotonic_ns() - before
        return row

    def summary(self):
        edges = list(contact_changes((x.start, x.end, x.contacts) for x in self.rows))
        return dict(run=self.scope[0], reference=self.scope[1], camera=self.camera,
                    samples=len(self.rows), through_revision=self.rows[-1].end if self.rows else None,
                    peak_revision=self.peak.camera_revision if self.peak else None,
                    sampled_edges=edges, missing_revision_ranges=list(self.gaps),
                    index_ns=self.index_ns,
                    meaning='Largest measured chromatic change on depth-compatible rays. '
                            'Contact edges bracket samples. Neither identifies a cause or permits action.')
