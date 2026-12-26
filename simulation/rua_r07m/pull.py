"""R07-A optional read-only reviews on the original OpenArm simulation policy.

Only the writer's thread touches sim and the job catalogue. The worker gets an
immutable request copy, a stream path, and a *dedicated* inference client.
No timer, automatic query, dispatch, retry or grading input.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
from threading import Event
from time import monotonic_ns
from uuid import uuid4

from agent import spec
from rua_r05m.session_binding import fingerprint
from rua_r06m.motion_review import MotionReview, matches, project, review, save


def task_ref(events):
    # A repeated instruction is a new occurrence, even with identical words.
    changes = events.get('research_followups', ())
    return dict(index=len(changes), after_turn=changes[-1]['after_turn'] if changes else None)


class PullReview(MotionReview):
    """Mixin in front of continuation.Single or .Pair; use review_session()."""

    def setup(self):
        cfg, api, task, budget = super().setup()
        api.append(spec('read_motion_review',
            '查询本会话的运动期复看目录，或传 review_id 非阻塞读取原意见。'
            'pending 只表示尚未就绪。旧图仅描述采样当时，可按原引用复看。'
            '不触发推理、动作或授权。',
            dict(review_id=dict(type='string', minLength=1))))
        return cfg, api, task, budget

    def tools_for(self, sim, tools):
        api = super().tools_for(sim, tools)
        for t in api:
            f = t['function']
            if f['name'] in self.writes:
                field = f['parameters']['properties']['during_motion']
                field['description'] = (
                    '可选。委托只读复看本次动作期间采集的一组订阅图像。'
                    '返回查询引用，动作回执不等待意见。可用 read_motion_review 自主查询。'
                    '首次符合 after_s 的采样可能早于后续变化。不会改变本次动作。')
        return api

    def _lookup(self, sim, events, key):
        job = self._reviews.get(key)
        if not job or job['start']['run'] != sim.run.name:
            return dict(status='unknown_reference', authorization=None)
        start, end = job['start'], job['end']
        now = task_ref(events)
        stamp = dict(review_id=key, source_task=deepcopy(start['task']), source_operation=start['operation'],
                     origin_run=start['run'], source_attempt=end.get('attempt'),
                     same_task=start['task'] == now,
                     same_operation_count=len(sim.ops) == start['operation'],
                     prefix_confirmed=end['confirmed'], authorization=None,
                     current_applicability=None, historical=True)
        # Counts can be reused after a rejected call. Never infer an attempt
        # from an equal ordinal. Match the original receipt and the journal.
        if not job['future'].done():
            return dict(stamp, status='pending')
        try:
            record = job['future'].result()
            if record['review_id'] != key:
                raise ValueError('foreign review')
            if not end['confirmed'] or not (1 <= start['operation'] <= len(sim.ops)
                    and sim.ops[start['operation'] - 1]['attempt_id'] == end['attempt']):
                return dict(stamp, status='prefix_unconfirmed', prefix_confirmed=False)
            historical = project(start, record, end)
            return dict(stamp, status=historical['status'],
                        review=deepcopy(historical))
        except Exception as exc:
            return dict(stamp, status='review_error', reason=type(exc).__name__)

    def call(self, sim, name, args, events):
        if name == 'read_motion_review':
            key = args.get('review_id')
            if key is None:
                return dict(status='catalogue', authorization=None, reviews=[
                    dict(review_id=k, source_task=deepcopy(j['start']['task']),
                         source_operation=j['start']['operation'], finished=j['future'].done())
                    for k, j in self._reviews.items() if j['start']['run'] == sim.run.name])
            result = self._lookup(sim, events, key)
            events.setdefault('motion_review_reads', []).append(
                dict(id=key, time_ns=monotonic_ns(), task=task_ref(events),
                     operation_count=len(sim.ops), status=result['status']))
            return result
        if name not in self.writes or 'during_motion' not in args:
            return super().call(sim, name, args, events)
        command = dict(args)
        request = deepcopy(command.pop('during_motion'))
        if sim.locked or getattr(sim.stream, 'reference', None) != request['reference']:
            return dict(status='not_started', dispatched=False, error='motion_review_unavailable')

        key = uuid4().hex
        folder = sim.run/'motion-reviews'/key
        done = Event()
        try:
            folder.mkdir(parents=True, exist_ok=False)
            start = dict(review_id=key, run=sim.run.name, task=task_ref(events),
                         tool=name, command=fingerprint(command), profile=self.profile,
                         mode=self.review_mode, operation=len(sim.ops)+1,
                         offset=(sim.run/'stream.jsonl').stat().st_size, reference=request['reference'],
                         views=list(sim.watch_views), request=request, start_s=float(sim.d.time),
                         start_ns=monotonic_ns())
            save(folder/'start.json', start)
            future = self._pool.submit(review, sim.run, folder, start, done, self.review_client)
        except Exception as exc:
            # Explicitly requested association could not be made. No writer entered.
            return dict(status='not_started', dispatched=False, error='review_setup_failed',
                        detail=type(exc).__name__)
        end = dict(confirmed=False, attempt=None)
        self._reviews[key] = dict(start=start, end=end, future=future)
        receipt = None
        try:
            # Removing only the envelope bypasses MotionReview's blocking path.
            receipt = super().call(sim, name, command, events)
        finally:
            # Nothing on the reader side can overwrite an exception or receipt
            # from the physical writer. Wake the serial arm even on failure.
            end['returned_ns'] = monotonic_ns()
            try:
                done.stop_offset = (sim.run/'stream.jsonl').stat().st_size
                end.update(stop_offset=done.stop_offset, returned_s=float(sim.d.time), attempt=(receipt or {}).get('attempt_id'))
                end['confirmed'] = matches(start, sim.ops, receipt, sim.locked)
                save(folder/'return.json', end)
            except Exception as exc:
                end.update(confirmed=False, archive_error=type(exc).__name__)
            finally:
                done.confirmed = end['confirmed']
                done.set()
        # Both timing conditions receive the same reference, never forced text.
        return dict(receipt, motion_review=dict(review_id=key, status='reference',
                    source_task=deepcopy(start['task']), operation=start['operation'],
                    prefix_confirmed=end['confirmed'], authorization=None))

    @contextmanager
    def review_session(self, main_client):
        """Drain for archival only at session exit, not at an action boundary."""
        if self.review_client is main_client or hasattr(self, '_pool'):
            raise ValueError('separate client and fresh policy required')
        self._reviews = {}
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix='openarm-review') as pool:
            self._pool = pool
            try:
                yield self
            finally:
                self._pool = None
