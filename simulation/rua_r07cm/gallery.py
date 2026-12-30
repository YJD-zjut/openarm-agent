"""Opt-in motion thumbnails on the native Panda sensor_history reader.

Only raw published packets in the session directory enter the projection.
No intervention log, task text, step heuristic, segmentation, body handle
or evaluator in the renderer. The journal says prepared, never delivered.
"""
import base64
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import math
from pathlib import Path
import re
from time import monotonic_ns
from zipfile import BadZipFile

import numpy as np
from PIL import Image


CAMERAS = ('agentview', 'robot0_eye_in_hand')


def step_range(args, keys, valid=CAMERAS):
    if 'step_labels' in args and type(args['step_labels']) is not bool:
        raise ValueError('step_labels must be a JSON boolean.')
    if (set(args) - {'overview', 'from_step', 'through_step', 'step_labels'}
            or args.get('overview') not in valid):
        raise ValueError('Use overview with a camera and optional range, or step alone.')
    for name in ('from_step', 'through_step'):
        if name in args and (type(args[name]) is not int or args[name] < 1):
            raise ValueError('Expected positive integer step bounds.')
    lo = args.get('from_step', 1)
    hi = args.get('through_step')
    if hi is not None and hi < lo:
        raise ValueError('Reversed interval.')
    return sorted(k for k in keys if lo <= k and (hi is None or k <= hi))


def sheet(keys, load, *, native=False, labels=False):
    """One full-frame tile per requested record. Never discard a step for ranking.

    The raster is bounded by twice the input side in each dimension. Return
    a mapping, not synthetic coloured annotations. Narrower intervals yield
    larger tiles. Exact images remain reachable through the original API.
    """
    if not keys:
        raise ValueError('No published frames in this interval.')
    cols = math.isqrt(len(keys) - 1) + 1
    rows = math.ceil(len(keys) / cols)
    sources = []
    canvas = None
    for i, k in enumerate(keys):
        rgb, src = load(k)
        if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
            raise ValueError('Invalid RGB frame.')
        if canvas is None:
            shape = rgb.shape
            w, h = (min(x, (2*x)//cols) for x in (shape[1], shape[0]))
            if native:
                if shape[:2] != (384,384):raise ValueError("Non-native Panda raster")
                w=h=384//cols
            if not w or not h:
                raise ValueError('Interval too large for a raster. Select a subrange.')
            canvas = Image.new('RGB', (384,384) if native else (cols*w, rows*h), color=(64, 64, 64))
        if rgb.shape != shape:
            raise ValueError('Mixed resolutions. Select a subrange.')
        frame = Image.fromarray(rgb)
        if (w, h) != frame.size:
            resampling = getattr(Image, 'Resampling', Image)
            frame = frame.resize((w, h), resampling.BOX)
        if labels:
            # Step labels are metadata for temporal disambiguation only. Draw
            # after tiling so the label remains legible at the delivered size.
            # They do not alter source pixels, hashes, or available frame selection.
            from PIL import ImageDraw
            draw = ImageDraw.Draw(frame)
            label_w = min(frame.width, max(28, int(frame.width * .45)))
            label_h = min(frame.height, max(12, int(frame.height * .16)))
            draw.rectangle((0, 0, label_w, label_h), fill=(245,245,245))
            draw.text((2, 1), f'{k}', fill=(0,0,0))
        tile = frame.tobytes()
        canvas.paste(frame, ((i % cols)*w, (i // cols)*h))
        sources.append(dict(src, key=k, tile_sha256=sha256(tile).hexdigest()))
    buf = BytesIO()
    canvas.save(buf, format='PNG')
    png = buf.getvalue()
    grid = dict(columns=cols, rows=rows, tile_wh=[w, h], steps=keys,
                image_sha256=sha256(png).hexdigest())
    return grid, sources, png


def frames(root, args, owners=None, *, native=False):
    """Use one immutable byte string per tile for both projection and attribution."""
    root = Path(root)
    camera = args['overview']
    labels = args.get('step_labels', False)
    keys = step_range(args, (int(m[1]) for p in root.glob('r05-frame-*.npz')
                             if (m := re.fullmatch(r'r05-frame-([1-9][0-9]*)\.npz',p.name))))
    last = None

    def load(k):
        nonlocal last
        path = root/f'r05-frame-{k}.npz'
        if path.is_symlink():
            raise ValueError('Expected native packet.')
        raw = path.read_bytes()
        digest = 'sha256:' + sha256(raw).hexdigest()
        with np.load(BytesIO(raw), allow_pickle=False) as z:
            step, stamp, t = (z[name].item() for name in ('step', 'capture_ns', 'time'))
            if (type(step) is not int or step != k or type(stamp) is not int or stamp < 1
                    or stamp > monotonic_ns() or type(t) not in (int, float)
                    or not math.isfinite(t) or (last and (stamp <= last[0] or t < last[1]))):
                raise ValueError('Packet identity or clock mismatch.')
            rgb = z[camera]
            last = (stamp, t)
        return rgb, dict(capture_ns=stamp, sim_s=t, evidence=digest,
                         producer=(owners or {}).get((root.name, k, digest, stamp)))
    return sheet(keys, load, native=native, labels=labels)


class HistoryGallery:
    """Mixin before SensorSession. All original reads and decisions pass through."""

    @property
    def model_tools(self):
        tools = deepcopy(super().model_tools)
        for item in tools:
            f = item['function']
            if f['name'] == 'sensor_history':
                f['description'] += (
                    ' Optional overview: browse a chronological grid of recorded images from one '
                    'camera, including earlier appearances no longer visible. Optional inclusive '
                    'from_step and through_step. Separate from a single step request. '
                    'Optional step_labels adds only step-number overlays. Samples can miss events. No current action snapshot.')
                f['parameters']['properties'].update(
                    overview=dict(type='string', enum=list(CAMERAS)),
                    from_step=dict(type='integer', minimum=1),
                    through_step=dict(type='integer', minimum=1),
                    step_labels=dict(type='boolean'))
        return tools

    def event(self, kind, **data):
        result = super().event(kind, **data)
        if kind == 'latest_window':
            # Existing clocked publication windows only. A missing/stale window
            # cannot label a historical exposure with the current task.
            self._record_owners(data)
        return result

    def _record_owners(self, data):
        begin, end = data.get('started_ns'), data.get('returned_ns')
        stages = data.get('stages')
        if (type(begin) is not int or type(end) is not int or not isinstance(stages, list)
                or not isinstance(data.get('call_id'), str) or not data.get('task')):
            return
        if not hasattr(self, '_gallery_origins'):
            self._gallery_origins = {}
        origins = self._gallery_origins
        for src in stages:
            if not isinstance(src, dict):
                continue
            stamp, step, ref = (src.get(k) for k in ('capture_ns', 'step', 'evidence'))
            if (type(stamp) is int and begin <= stamp < end and type(step) is int
                    and isinstance(ref, str)):
                key = self.arm.run.name, step, ref, stamp
                item = dict(task=data['task'], call_id=data['call_id'])
                origins[key] = item if origins.get(key, item) == item else None

    def actor(self, cid, name, args):
        # A range request is a historical visual read too.  If the model omits
        # `overview` while supplying range bounds, use the documented default
        # camera without choosing a frame or injecting evidence.  Single-step
        # requests remain owned by SensorSession.
        if name != 'sensor_history' or not isinstance(args, dict):
            return super().actor(cid, name, args)
        is_gallery = 'overview' in args or any(k in args for k in ('from_step', 'through_step'))
        if not is_gallery:
            return super().actor(cid, name, args)
        args = dict(args)
        args.setdefault('overview', 'agentview')
        if not cid or cid in self.seen:
            raise ValueError('duplicate call')
        self.seen.add(cid)
        self.event('sensor_request', call_id=cid, args=args, source=self.source)
        run = self.arm.run
        consumer = getattr(self, 'active_task_event', None)
        started = monotonic_ns()
        try:
            grid, sources, png = frames(run, args, getattr(self, '_gallery_origins', None), native=True)
        except (KeyError, ValueError, OSError, TypeError, EOFError, BadZipFile, OverflowError) as exc:
            reason = str(exc) if type(exc) is ValueError else type(exc).__name__
            reply = dict(status='not_started', reason=reason, dispatched=False)
        else:
            camera = args['overview']
            caption = (f"Historical {camera} thumbnails, {grid['columns']} columns. "
                       f"Left to right, top to bottom, sensor steps {grid['steps']}. "
                       "Unsampled intervals unknown. No current snapshot or motion authority.")
            reply = dict(status='read', camera=camera, historical=True, action_snapshot=False,
                         executed=False, execution_authorization=None, **grid)
            self.extra = dict(role='user', content=[
                dict(type='text', text=caption),
                dict(type='image_url', image_url=dict(
                    url='data:image/png;base64,'+base64.b64encode(png).decode('ascii')))])
            self.event('gallery_prepared', call_id=cid, run=run.name, consumer=consumer,
                       started_ns=started, ready_ns=monotonic_ns(), sources=sources, grid=grid,
                       camera=camera)
        self.event('sensor_result', call_id=cid, result=reply)
        return reply
