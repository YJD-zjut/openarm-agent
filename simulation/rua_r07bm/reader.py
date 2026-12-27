"""OpenArm sensor-side index + optional professional review. No simulator handle.

One explicit subscription owner. Index only original verified publications.
Scheduling does not wait on the motor loop. A *requested* read joins the index
at an already published writer watermark. It never waits for a future motion.
"""
from bisect import bisect_right
from dataclasses import asdict
import json
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic_ns
from uuid import uuid4

from agent import spec
from rua_r06m.openarm_feed import OpenArmFeed
from rua_r07m.pull import task_ref
from .changes import Timeline
from .specialist import measure, check_rays


class CaptureWindows:
    """Track calls of this *single writer* on the native monotonic clock.

    Only the actor records and resolves these spans. A reader may be attached
    later, even after a change of intent at the exact same simulated time.
    Never assign a task to an unobserved interval, or from simulation time.
    """
    def __init__(self):
        self.calls = {}

    def record(self, scope, start, end, task):
        self.calls.setdefault(scope, []).append((start, end, dict(task)))

    def owner(self, scope, view):
        calls = self.calls.get(scope, ())
        i = bisect_right(calls, view['captured_ns'], key=lambda span: span[0]) - 1
        if i >= 0:
            start, end, task = calls[i]
            if start <= view['captured_ns'] <= view['published_ns'] < end:
                return dict(task)
        return None


class Reader:
    timeline = Timeline

    def __init__(self, run, ref, cameras, camera, task, selection, query, predict, overlap,
                 *, windows=None, after_sample=False):
        self.key = uuid4().hex
        self.path = Path(run)/(self.key+'.changes.jsonl')
        if selection not in ('latest', 'change') or camera not in cameras:
            raise ValueError('unknown selection or camera')
        if query is not None and (not isinstance(query, str) or not query.strip()):
            raise ValueError('empty query')
        if overlap and not query:
            raise ValueError('no professional query')
        if after_sample and (not overlap or selection != 'change'):
            raise ValueError('later sample only applies to change prefetch')
        self.task, self.selection, self.query = task, selection, query
        self.predict, self.overlap = predict, overlap
        self.windows = windows if windows is not None else CaptureWindows()
        self.after_sample = after_sample
        self.stop = Event()
        self.lock = Lock()
        self.index = self.timeline((Path(run).name, ref), camera)
        self.feed = OpenArmFeed(run, ref, cameras, self._event, live_after_ns=monotonic_ns())
        self.sources = {}
        self.last = self.cache = self.failure = None
        self._write('attach', key=self.key, reference=ref, cameras=cameras, camera=camera, task=task,
                    selection=selection, query=query, overlap=overlap, after_sample=after_sample)
        self.thread = Thread(target=self._loop, name='change-'+self.key[:8])
        self.thread.start()

    def _write(self, event, **fields):
        with self.path.open('a') as f:
            print(json.dumps(dict(event=event, ns=monotonic_ns(), **fields), allow_nan=False), file=f)

    def _event(self, kind, **data):
        if kind == 'queued':
            src = data['source']
            cam = self.index.camera
            obs = self.feed.observation(src, cam) if cam in src['views'] else None
            row = self.index.add(src, obs)
            if obs is not None:
                self.last = row
                self.sources[row.camera_revision] = src
            self._write('indexed', sample=asdict(row), src=src)
        elif kind == 'gap':
            self._write(kind, **data)

    def _poll(self):
        self.feed.poll()
        # Observe which exposure the original latest-only path would select.
        item = self.feed.box.take()
        if item:
            assert item['source']['step'] == self.index.rows[-1].end
            self.feed.box.finish(item['seq'], 'indexed')
        return self.index.peak if self.selection == 'change' else self.last

    def _obs(self, row):
        return self.feed.observation(self.sources[row.camera_revision], self.index.camera)

    def _origin(self, row):
        if row.camera_revision is None:
            return None
        view = self.sources[row.camera_revision]['views'][self.index.camera]
        return self.windows.owner(self.index.scope, view)

    def _speculate(self, row):
        if not self.overlap or row is None:
            return False
        if self.selection == 'latest':
            return True
        # Avoid spending a forward on each rising record. A later comparable
        # sample can leave an older peak selected. This is only a scheduling
        # option. The first or final frame can always be read immediately.
        return row.overlap['mean_change'] > 0 and (not self.after_sample or (
            self.last.camera_revision > row.camera_revision
            and self.last.overlap['mean_change'] is not None))

    def _measure(self, row, reason, query=None):
        query = self.query if query is None else query
        if self.cache is not None and self.cache[0] == row and self.cache[1]['query'] == query:
            return
        self._write('selected', sample=asdict(row), reason=reason,
                    latest_revision=self.last.camera_revision)
        result, regions = measure(self._obs(row), query, self.predict)
        self.cache = row, result, regions
        self._write('prepared', sample=asdict(row), result=result, reason=reason)

    def _loop(self):
        while not self.stop.is_set():
            with self.lock:
                if self.failure or self.stop.is_set():
                    return
                try:
                    row = self._poll()
                    if not self.stop.is_set() and self._speculate(row):
                        self._measure(row, 'opt_in_prefetch')
                except Exception as exc:
                    self.failure = type(exc).__name__
                    self._write('failed', error=self.failure)
                    return
            self.stop.wait(.01)  # idle polling only, no maximum age or attempts

    def close(self):
        self.stop.set()
        self.thread.join()

    def read(self, published, consumer_task, include_directory=False, *, project=None, query=None):
        requested = monotonic_ns()
        with self.lock:
            if self.failure:
                return dict(error=self.failure, executed=False, authorization=None)
            try:
                return self._read(requested, published, consumer_task, include_directory, project, query)
            except Exception as exc:
                # A failed or ambiguous inference must not be silently reissued.
                self.failure = type(exc).__name__
                self._write('failed', error=self.failure)
                raise

    def _read(self, requested, published, consumer_task, directory, project=None, query=None):
        row = self._poll()
        summary = self.index.summary()
        if not row or published != summary['through_revision']:
            self._write('incomplete', published=published, summary=summary)
            return dict(status='incomplete', through=summary['through_revision'],
                        requested=published, authorization=None, executed=False)
        if project is not None:
            # Optional read-side query, at this locked publication boundary.
            # Missing evidence does not poison the index or issue an inference.
            row, info = project(self)
            if row is None:
                return dict(status='unavailable', projection=info, authorization=None, executed=False)
            summary['projection'] = info
        initial = next(r for r in self.index.rows if r.camera_revision is not None)
        reply = dict(summary, index_id=self.key, producer_task=self._origin(row),
                     index_task=self.task, consumer_task=consumer_task,
                     latest_task=self._origin(self.last), initial_task=self._origin(initial),
                     selected_revision=row.camera_revision, latest_revision=self.last.camera_revision,
                     selected_s=row.time_s, latest_s=self.last.time_s,
                     selected_state=row.state_id, latest_state=self.last.state_id,
                     evidence=row.camera_evidence, latest_evidence=self.last.camera_evidence,
                     historical=True, authorization=None, executed=False, status='read')
        if directory:
            reply['directory'] = [dict(asdict(x), camera_task=self._origin(x)) for x in self.index.rows]
        if query is not None or self.query:
            self._measure(row, 'explicit_read', query)
            _, result, regions = self.cache
            # Recheck original bytes, reference and newest state at retrieval.
            if row.camera_evidence != self.sources[row.camera_revision]['views'][self.index.camera]['evidence']:
                raise ValueError('unbound evidence')
            self._obs(row)
            reply['comparison'] = check_rays(regions, self._obs(initial), self._obs(self.last))
            reply['review'] = {k:v for k,v in result.items() if k != 'backend'}
            reply['review'].update(request_id=result['backend']['client_request_id'],
                                    image_sha256=result['backend']['image_sha256'],
                                    meaning='Uncalibrated CLIPSeg regions, visible surfaces only.')
        else:
            self._obs(row)
            if self.last is not row:
                self._obs(self.last)
        self._write('tool_return', requested_ns=requested, published=published,
                    producer_task=reply['producer_task'], latest_task=reply['latest_task'],
                    index_task=self.task,
                    task=consumer_task, selected=row.camera_revision,
                    request=(reply.get('review') or {}).get('request_id'))
        return reply


class MotionHistory:
    """Opt in before the existing OpenArm policy. Model chooses queries and reads."""
    def __init__(self, *, professional, **kwargs):
        super().__init__(**kwargs)
        self.indices = {}
        self._capture_windows = CaptureWindows()
        self._device = Lock()
        def serialized(*args):
            with self._device:
                return professional(*args)
        self._professional = serialized

    def close_indices(self):
        for reader in self.indices.values():
            reader.close()

    def setup(self):
        cfg, api, task, budget = super().setup()
        ref = dict(type='string', minLength=1)
        api.extend([
            spec('index_motion_history',
                 '可选只读。按已有相机订阅建立历史索引，选最新或相对首帧同深度视线色差最大的帧。'
                 '可附 CLIPSeg 描述，在请求读取时测量或选择提前计算。不会替换原订阅。'
                 '变化预取可选 after_sample，等后续可比图仍选中该帧才预取，显式读取不等新图。'
                 '运动视角、阴影与遮挡也能产生色差，不能确认物体身份。',
                 dict(reference=ref, camera=dict(type='string', enum=['d415','d435']),
                      selection=dict(type='string', enum=['latest','change']),
                      description=ref, prefetch=dict(type='boolean'), after_sample=dict(type='boolean')),
                 ['reference','camera','selection']),
            spec('read_motion_index',
                 '显式读到已发布的记录，可附全部索引，查询可能需等待专业模型。'
                 '引用可用 read_watch_images 查原图。producer_task 为所选图采集时任务，'
                 'index_task 为挂索引时任务，来源不明为空。历史记录不是动作快照或许可。',
                 dict(index_id=ref, directory=dict(type='boolean')), ['index_id'])])
        return cfg, api, task, budget

    def _reader_type(self, args):
        return Reader

    def _read_options(self, args):
        return {}

    def call(self, sim, name, args, events):
        if name not in ('index_motion_history','read_motion_index'):
            # All native publications here are synchronous within the original
            # caller. Do not wait for the reader, touch the controller or alter
            # its result. Leave unpaired captures unknown after an exception.
            begin = monotonic_ns()
            result = super().call(sim, name, args, events)
            end = monotonic_ns()
            stream = getattr(sim, 'stream', None)
            # A partial stream during teardown must not turn a completed or
            # unknown physical receipt into an observer-side exception.
            log = getattr(stream, 'log', None)
            last = log[-1] if isinstance(log, list) and log else None
            published = last.get('published_ns') if isinstance(last, dict) else None
            ref = getattr(stream, 'reference', None)
            if type(published) is int and begin <= published < end and isinstance(ref, str):
                self._capture_windows.record((sim.run.name, ref), begin, end, task_ref(events))
            return result
        try:
            if name == 'index_motion_history':
                ref = args['reference']
                if getattr(sim.stream, 'reference', None) != ref:
                    raise ValueError('subscribe first or read existing camera history directly')
                factory = self._reader_type(args)
                reader = factory(sim.run, ref, tuple(sim.watch_views), args['camera'], task_ref(events),
                                args['selection'], args.get('description'), self._professional,
                                args.get('prefetch', False), windows=self._capture_windows,
                                after_sample=args.get('after_sample', False))
                self.indices[reader.key] = reader
                return dict(status='attached', index_id=reader.key, reference=ref,
                            authorization=None, executed=False)
            reader = self.indices[args['index_id']]
            run, ref = reader.index.scope
            if run != sim.run.name:
                raise ValueError('different run')
            return reader.read(len(sim.subscriptions[ref].log), task_ref(events),
                               args.get('directory', False), **self._read_options(args))
        except (KeyError, ValueError, TypeError, OSError, RuntimeError) as exc:
            return dict(status='unavailable', error=type(exc).__name__,
                        executed=False, authorization=None)
