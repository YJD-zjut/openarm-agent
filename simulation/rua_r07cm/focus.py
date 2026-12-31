"""Retrospective change at an explicitly requested location on the first image.

The optional preparer consumes exactly the old depth-weighted signal, without
a second neural model. No user goal, future query, visibility oracle or object ID.
It indexes image tiles, not tracked objects. Clocks on this host only.
"""
from time import monotonic_ns

import numpy as np

from rua_r07bm.changes import Timeline, contrast
from rua_r07bm.reader import MotionHistory, Reader


CELL = 16  # Spatial resolution of the sketch, not a filter on original exposures.


def fixed(a, b):
    return (a.view.valid.shape == b.view.valid.shape
            and np.array_equal(a.K, b.K)
            and np.array_equal(a.view.source['T_base_camera'], b.view.source['T_base_camera']))


def _fixed_cell(first, now, sl):
    # Same sensor rays and units as B contrast. Avoid materializing a dense
    # change image on an explicit local read. Never use on a moving view.
    if not fixed(first, now):
        return None
    valid = first.view.valid[sl] & now.view.valid[sl]
    z = now.view.depth[sl]
    scale = np.sqrt(first.K[0, 0] * first.K[1, 1])
    err = np.zeros_like(z, dtype=np.float32)
    np.divide((z - first.view.depth[sl]) * scale, z, out=err, where=valid)
    weights = valid / (1. + err * err)
    d = now.rgb[sl].astype(np.float32) - first.rgb[sl]
    energy = np.ptp(d, axis=2) * weights
    return tuple(reduce_grid(a)[0,0] for a in (energy,weights))


def reduce_grid(data):
    """Use exact edge rectangles even when width/height are not divisible by CELL."""
    vertical = np.add.reduceat(data, np.arange(0, data.shape[0], CELL), axis=0,
                               dtype=np.float64)
    return np.add.reduceat(vertical, np.arange(0, data.shape[1], CELL), axis=1)


class SpatialTimeline(Timeline):
    def __init__(self, scope, camera):
        super().__init__(scope, camera)
        self.sketch = {}
        self.prepare_ns = 0
        self.ready_ns = None

    def _compare(self, revision, obs):
        stats, energy, weights = contrast(self.initial, obs)
        t = monotonic_ns()
        self.sketch[revision] = ((reduce_grid(energy), reduce_grid(weights))
                                 if fixed(self.initial, obs) else None)
        self.ready_ns = monotonic_ns()
        self.prepare_ns += self.ready_ns - t
        return stats


class SeparatePreparation(Reader):
    """An optional automatic read should not evict a different requested read.

    Reader holds the lock through sampling and measurement. Keep one optional
    worker-side result per reader, keyed by the exact immutable row and query.
    The foreground still checks source bytes, current and first exposures on
    consumption and has the same error quarantine as before.
    """
    _automatic = None

    def _measure(self, row, reason, query=None):
        if not self.overlap:
            return super()._measure(row, reason, query)
        word = self.query if query is None else query
        passive = reason == 'opt_in_prefetch'
        if self._automatic is not None and self._automatic[0] == row and self._automatic[1]['query'] == word:
            if not passive:
                self.cache = self._automatic
            return
        old = self.cache
        super()._measure(row, reason, query)
        if passive:
            self._automatic, self.cache = self.cache, old


class SpatialReader(SeparatePreparation):
    timeline = SpatialTimeline


def location(reader, focus):
    """Run inside Reader's read lock, after matching the original publication frontier."""
    start = monotonic_ns()
    idx = reader.index
    first = idx.initial
    rows = [r for r in idx.rows if r.camera_revision is not None]
    if reader.selection != 'change':
        return None, dict(reason='use a change index for a location query')
    if (not isinstance(focus, dict) or set(focus) != {'revision', 'x', 'y'}
            or any(type(i) is not int for i in focus.values())
            or not rows or focus['revision'] != rows[0].camera_revision):
        return None, dict(reason='need the original first revision and integer x and y')
    x, y = focus['x'], focus['y']
    h, w = first.view.valid.shape
    if not 0 <= x < w or not 0 <= y < h:
        return None, dict(reason='outside image')
    if not first.view.valid[y, x]:
        return None, dict(reason='initial depth unknown at query')
    i, j = y // CELL, x // CELL
    left, top = j * CELL, i * CELL
    right, bottom = min(w, left + CELL), min(h, top + CELL)
    sl = np.s_[top:bottom, left:right]
    cached = isinstance(idx, SpatialTimeline)
    if cached:
        # A new question can be asked without any professional query; in
        # that case the ordinary two-packet check omits the reference.
        reader._obs(rows[0])
    scores = []
    winner = None
    best = None
    for r in rows:
        k = r.camera_revision
        if cached:
            grids = idx.sketch[k]
            pair = (g[i, j] for g in grids) if grids is not None else None
        else:
            pair = _fixed_cell(first, reader._obs(r), sl)
        if pair is None:
            scores.append(dict(revision=k, status='rays_changed'))
            continue
        amount, mass = map(float, pair)
        score = amount / ((bottom-top)*(right-left)) if mass > 0 else None
        scores.append(dict(revision=k, change=score, effective_px=mass))
        if score is not None and (best is None or score > best):
            winner, best = r, score
    info = dict(focus=focus, xyxy_half_open=[left, top, right, bottom], change=best,
                first_evidence=rows[0].camera_evidence, prepared=cached,
                last_prepared_ns=idx.ready_ns if cached else None,
                prepare_ns=idx.prepare_ns if cached else 0,
                grid_bytes=sum(a.nbytes for v in idx.sketch.values() if v for a in v) if cached else 0,
                count=len(rows), skipped_view_changes=sum('status' in r for r in scores),
                ranking_ns=monotonic_ns() - start,
                meaning='Local chromatic peak at fixed rays. Ties use earliest. Global peak unchanged. '
                        'Lighting, motion or occlusion can dominate. Not evidence of identity or task success.')
    reader._write('location', info=info, scores=scores,
                  selected=winner.camera_revision if winner else None)
    if len([r for r in scores if r.get('change') is not None]) < 2:
        return None, dict(info, reason='no second comparable observation')
    return winner, info


class FocusHistory(MotionHistory):
    """Adds a location to a READ, not an identity or filter to the subscription."""
    def setup(self):
        cfg, api, task, budget = super().setup()
        for item in api:
            f = item['function']
            if f['name'] == 'index_motion_history':
                f['parameters']['properties']['prepare_spatial'] = dict(type='boolean')
                f['description'] += (' 可选 prepare_spatial 在已有曝光上准备分区统计，不提前调用视觉模型。'
                                     '无需预先指定位置，不准备也可查。')
            elif f['name'] == 'read_motion_index':
                f['parameters']['properties']['description'] = dict(type='string', minLength=1)
                f['description'] += ' 可在本次读取时指定或改用新的 CLIPSeg description，无需在建立索引前预知。'
                f['parameters']['properties']['focus'] = dict(type='object', properties={
                    k: dict(type='integer') for k in ('revision','x','y')},
                    required=['revision','x','y'], additionalProperties=False)
                f['description'] += (' change 索引可选 focus 指定本相机首记录 revision 与首图像素 x,y，'
                                     '查该16×16格在可比固定视线上的最大色差帧，右下边格可能更小。'
                                     '返回整帧的原测量，peak_revision 仍指全图。位置不等于身份。')
        return cfg, api, task, budget

    def _reader_type(self, args):
        prepare = args.get('prepare_spatial', False)
        if type(prepare) is not bool:
            raise ValueError('boolean required')
        if prepare:
            return SpatialReader
        return SeparatePreparation if args.get('prefetch') else Reader

    def _read_options(self, args):
        opts = {}
        if 'description' in args:
            query = args['description']
            if not isinstance(query, str) or not query.strip():
                raise ValueError('empty review')
            opts['query'] = query
        if 'focus' in args:
            opts['project'] = lambda reader: location(reader, args['focus'])
        return opts
