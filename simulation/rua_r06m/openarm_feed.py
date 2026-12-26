"""OpenArm subscription -> R06 Inbox. Read-only, no physics or inference.

Each native publication carries ONE camera. Aggregate only publications made
from the same saved body state. Never pair by nearest time or pool depths.
One producer/poller per reference, independent explicit reads through Inbox.
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from threading import RLock
from time import monotonic_ns
from types import SimpleNamespace

from rua_r04.history import frame
from rua_r06.stream import Inbox


class _RevisionLog(dict):
    """Index by native revision - 1, without filling gaps with fake events."""
    def __len__(self):
        return self.last

    last = 0


def _manifest(payload):
    raw = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()
    return 'sha256:' + sha256(raw).hexdigest()


class OpenArmFeed:
    """views is the actual subscription, in either order, including one camera.

    Default playback never compares the current boot's clock to a stored one.
    live_after_ns requires a known same-clock producer attached in this boot.
    Reader observations, including the most recent, grant no motion authority.
    """
    def __init__(self, run, reference, views, emit, *, live_after_ns=None):
        self.run = Path(run)
        self.stream_dir = self.run / 'stream'
        self.reference = reference
        self.views = tuple(views)
        if not (isinstance(reference, str) and reference and self.views and
                set(self.views) <= {'d415', 'd435'} and len(set(self.views)) == len(self.views)):
            raise ValueError('invalid subscription')
        if live_after_ns is not None and not (
                type(live_after_ns) is int and 0 < live_after_ns <= monotonic_ns()):
            raise ValueError('invalid attachment')
        self.since = live_after_ns
        self.emit = emit
        self.box = Inbox(self.run.name, 'OpenArm', emit)
        self.log = _RevisionLog()
        self.subscriptions = {reference: SimpleNamespace(log=self.log)}
        self.lock = RLock()
        self.offset = 0
        self.closed = False
        self.pending = {}
        self.known = set()

    def _verified(self, rev):
        e, obs = frame(self, self.reference, rev)
        b = obs.body
        if (e['quat_xyzw'] != b['quat_xyzw'] or e['slides_m'] != b['finger_slides_m']
                or e['contacts'] != b['finger_contacts'] or e['orientation_source'] != 'tcp'):
            raise ValueError('state mismatch')
        return e, obs

    def _source(self, entries):
        events = [self.log[r-1] for r in entries]
        first, last = events[0], events[-1]
        state = entries[first['revision']]
        if any(b != state for b in entries.values()):
            raise ValueError('body mismatch')
        views = {}
        for e in events:
            views[e['camera']] = {k: e[k] for k in (
                'file', 'revision', 'captured_ns', 'received_ns', 'sensor_ready_ns',
                'published_ns', 'calibration_sha256', 'evidence')}
        packet = dict(run=self.run.name, body='OpenArm', reference=self.reference,
                      frame='base', source='openarm_sim_rgbd', state=deepcopy(state),
                      sim_s=first['time_s'], step=last['revision'],
                      step_unit='last camera revision within subscription',
                      views=views, absent=[c for c in self.views if c not in views],
                      capture_ns=first['captured_ns'], last_capture_ns=last['captured_ns'])
        packet['evidence'] = _manifest(packet)
        now = monotonic_ns()
        if self.since is None:
            # Original producer ingest. A replay has no contemporaneous Inbox read.
            return dict(packet, received_ns=last['received_ns'], mode='playback',
                        received_role='recorded producer ingest', reader_ns=now)
        if last['published_ns'] > now:
            raise ValueError('producer clock ahead of reader')
        mode = 'after_attach' if first['captured_ns'] >= self.since else 'backlog'
        return dict(packet, received_ns=now, mode=mode,
                    received_role='reader verified', reader_ns=now)

    def _flush(self):
        if self.pending:
            self.box.submit(self._source(self.pending))
            self.pending.clear()

    def add(self, event):
        """Ingest one published row. Reject bad metadata before advancing."""
        with self.lock:
            if self.closed:
                raise ValueError('producer ended')
            e = deepcopy(event)
            r, sid, cam = e['revision'], e['state_id'], e['camera']
            times = [e[k] for k in ('captured_ns','received_ns','sensor_ready_ns','published_ns')]
            if (type(r) is not int or r <= self.log.last or
                    (e['clock'], e['body_id'], e['source'], e['frame']) !=
                    ('local_monotonic', 'openarm_v1_sim', 'openarm_sim_rgbd', 'base')
                    or cam not in self.views or (sid, cam) in self.known
                    or not all(type(t) is int and t > 0 for t in times) or times != sorted(times)
                    or (self.since is not None and times[-1] > monotonic_ns())):
                raise ValueError('source, order or clock')
            previous = self.log.last
            if previous:
                old = self.log[previous-1]
                # Exposure need not wait for earlier processing/publication.
                # A single producer still orders its own capture/ingest/publish
                # clocks; revisions and captured body identity remain separate.
                if (times[0] < old['captured_ns'] or times[1] < old['received_ns'] or
                        times[3] < old['published_ns'] or e['time_s'] < old['time_s']):
                    raise ValueError('late source')
            same = bool(self.pending) and self.log[previous-1]['state_id'] == sid
            if not same and any((sid,c) in self.known for c in self.views):
                raise ValueError('noncontiguous state')
            self.log[r-1] = e
            self.log.last = r
            try:
                _, obs = self._verified(r)
                if same and obs.body != self.pending[previous]:
                    raise ValueError('different physical states')
            except Exception:
                del self.log[r-1]
                self.log.last = previous
                raise
            if r != previous+1:
                self.emit('gap',reference=self.reference,first=previous+1,last=r-1)
            if not same:
                self._flush()
            self.pending[r] = obs.body
            self.known.add((sid,cam))
            if len(self.pending) == len(self.views):
                self._flush()

    def poll(self):
        """Follow complete records only. Producer must signal its own end."""
        path = self.run / 'stream.jsonl'
        if not path.exists():
            return
        with path.open('rb') as f:
            f.seek(self.offset)
            while (line := f.readline()).endswith(b'\n'):
                event = json.loads(line)
                if event['reference'] == self.reference:
                    self.add(event)
                self.offset = f.tell()

    def finish_publications(self):
        with self.lock:
            self._flush()
            self.closed = True

    def request(self, revision, request):
        """Explicit reads bypass automatic coalescing, even after producer end."""
        with self.lock:
            if (type(revision) is not int or revision-1 not in self.log
                    or not isinstance(request, str) or not request):
                raise ValueError('missing request or revision')
            _, obs = self._verified(revision)
            return self.box.submit(self._source({revision: obs.body}), request=request)

    def observation(self, source, camera):
        """Re-read the selected bytes, including intrinsics, pose and depth."""
        with self.lock:
            fields = {k:v for k,v in source.items() if k not in
                      ('evidence','mode','received_ns','received_role','reader_ns')}
            if source['evidence'] != _manifest(fields):
                raise ValueError('changed source')
            info = source['views'][camera]
            revision = info['revision']
            if type(revision) is not int or revision-1 not in self.log:
                raise ValueError('unknown revision')
            e, obs = self._verified(revision)
            if (source['run'] != self.run.name or source['reference'] != self.reference
                    or source['body'] != 'OpenArm' or camera != e['camera']
                    or source['state'] != obs.body or source['sim_s'] != obs.identity.time_s
                    or info['evidence'] != e['evidence']
                    or any(e[k] != v for k,v in info.items())):
                raise ValueError('changed binding')
            return obs
