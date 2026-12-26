"""Isolated write/read protocol controls. No service, model or physics."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic_ns
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from rua_r06m.continuation import Single, Pair
from rua_r06m.motion_review import exposure, save
from .pull import PullReview


class Body:
    writes = {'move'}
    profile = 'local fixture'
    def call(self, sim, name, args, events):
        sim.calls.append((name, args))
        if name == 'move':
            if args.get('throw'):
                raise RuntimeError('writer')
            if args.get('refuse'):
                return dict(dispatched=False)
            sim.d.time += 1
            op = dict(tool=name, operation_number=len(sim.ops)+1,
                      status='completed', attempt_id='x'+str(len(sim.ops)))
            sim.ops.append(op)
            return dict(op, execution_unknown=True) if args.get('unknown') else dict(op)
        return 'unmodified'


class Policy(PullReview, Body):
    pass


def opinion(run, folder, start, done, client):
    done.wait(5)
    t = start['start_ns']
    now = monotonic_ns()
    return dict(status='opinion', review_id=start['review_id'], reference='r',
                capture_ns=t, publication_ns=t, send_ns=now, reply_ns=now,
                ready_ns=now, sample_s=start['start_s'], revisions={'d415':9},
                state='s', text='observation')


class Tests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root/'stream.jsonl').touch()
        self.s = SimpleNamespace(run=root, calls=[], d=SimpleNamespace(time=0), ops=[],
                locked=False, stream=SimpleNamespace(reference='r'), watch_views=['d415'])
        self.ev = {}
        self.opts = dict(during_motion=dict(reference='r', question='seen?'))
        self.p = Policy(review_client=Mock())
        context = self.p.review_session(Mock())
        context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)

    def call(self, name='move', **args):
        return self.p.call(self.s, name, args, self.ev)

    def read(self, key):
        return self.call('read_motion_review', review_id=key)

    def finished(self, **args):
        r = self.call(**self.opts, **args)
        k = r['motion_review']['review_id']
        self.p._reviews[k]['future'].result(timeout=5)
        return self.read(k)

    def test_pending_late_retrieval_after_same_words_and_new_write(self):
        gate = Event()
        self.addCleanup(gate.set)
        def delayed(*a):
            self.assertTrue(gate.wait(5), 'writer blocked on reader')
            return opinion(*a)
        with patch('rua_r07m.pull.review', delayed):
            out = self.call(**self.opts, mm=7)
            k = out['motion_review']['review_id']
            self.assertEqual(self.read(k)['status'], 'pending')
            self.assertEqual(self.s.calls, [('move', {'mm':7})])
            out['motion_review']['source_task']['index'] = 88
            self.ev['research_followups'] = [dict(task='same words', after_turn=4)]
            another = self.call(mm=8)
            self.assertEqual(another, self.s.ops[-1])
            gate.set()
            self.p._reviews[k]['future'].result(timeout=5)
            result = self.read(k)
            self.assertEqual(result['source_task'], dict(index=0, after_turn=None))
            self.assertFalse(result['same_task'] or result['same_operation_count'])
            self.assertFalse(result['review']['ready_before_return'])
            self.assertTrue(result['historical'] and result['prefix_confirmed'])
            self.assertEqual(result['source_attempt'], 'x0')
            self.assertIsNone(result['authorization'])
            self.assertIsNone(result['current_applicability'])
            self.assertEqual(result['review']['opinion'], 'observation')
            self.assertEqual(len(self.s.calls), 2)
            self.assertEqual(self.read(k), result)
            self.s.ops[0]['attempt_id'] = 'foreign'
            self.assertFalse(self.read(k)['prefix_confirmed'])
            self.assertNotIn('review', self.read(k))
            self.s.run = self.s.run/'other'
            self.assertEqual(self.read(k)['status'], 'unknown_reference')
            self.assertEqual(self.call('read_motion_review')['reviews'], [])

    def test_refusal_then_same_count_never_confirms_old_write(self):
        with patch('rua_r07m.pull.review', opinion):
            stale = self.finished(refuse=True)
            live = self.finished()
            self.assertTrue(live['prefix_confirmed'])
            self.assertEqual(self.read(stale['review_id'])['status'], 'prefix_unconfirmed')
            self.assertEqual(self.finished(unknown=True)['status'], 'prefix_unconfirmed')
            self.assertEqual(len(self.s.ops), 2)

    def test_no_alias_or_implicit_dispatch(self):
        p = Policy(review_client=self.p.review_client)
        with self.assertRaises(ValueError), p.review_session(self.p.review_client):
            pass
        self.s.stream.reference = 'different'
        self.assertFalse(self.call(**self.opts)['dispatched'])
        self.assertEqual(self.call('observe'), 'unmodified')
        self.assertEqual(self.s.calls, [('observe', {})])

    def test_archive_errors_and_writer_exception(self):
        with patch('rua_r07m.pull.save', side_effect=OSError()):
            self.assertFalse(self.call(**self.opts)['dispatched'])
        self.assertFalse(self.s.calls)
        def missing(path, obj):
            if path.name == 'return.json':
                raise OSError('return archive')
            save(path, obj)
        with patch('rua_r07m.pull.save', missing), patch('rua_r07m.pull.review', opinion):
            self.assertEqual(self.finished()['status'], 'prefix_unconfirmed')
            with self.assertRaisesRegex(RuntimeError, 'writer'):
                self.call(**self.opts, throw=True)
        self.assertEqual(len(self.s.ops), 1)

    def test_reader_fault_keeps_writer_and_no_retry(self):
        with patch('rua_r07m.pull.review', side_effect=OSError()) as reader:
            result = self.call(**self.opts)
            handle = result.pop('motion_review')
            self.assertEqual(result, self.s.ops[-1])
            with self.assertRaises(OSError):
                self.p._reviews[handle['review_id']]['future'].result(timeout=5)
            self.assertEqual(self.read(handle['review_id'])['status'], 'review_error')
            self.assertEqual(reader.call_count, 1)

    def test_reader_queued_past_boundary_does_not_parse_later_suffix(self):
        done = Event()
        done.stop_offset = 0
        done.set()
        args = dict(reference='r', views=['d415'], start_ns=monotonic_ns(), offset=0)
        (self.s.run/'stream.jsonl').write_text('from next write\n')
        self.assertIsNone(exposure(self.s.run, args, done))

    def test_original_action_contract_and_all_tools_available(self):
        for body in Single, Pair:
            class Candidate(PullReview, body):
                pass
            kwargs = dict(task='generic', semantic_port=12345)
            base, opt = body(**kwargs), Candidate(review_client=Mock(), **kwargs)
            old, new = base.setup()[1], opt.setup()[1]
            self.assertEqual(old, new[:-1])
            self.assertEqual(new[-1]['function']['name'], 'read_motion_review')
            self.assertEqual(opt.writes, base.writes)
            added = opt.tools_for(self.s, new)
            for entry in added[:-1]:
                f = entry['function']
                if f['name'] in base.writes:
                    self.assertNotIn('during_motion', f['parameters']['required'])
                    del f['parameters']['properties']['during_motion']
            self.assertEqual(added[:-1], base.tools_for(self.s, old))
