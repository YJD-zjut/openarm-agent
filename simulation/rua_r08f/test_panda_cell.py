"""No simulation, tokens or actuators. Exercise the original transport, child and owner."""
import json
from threading import Event,get_ident
import unittest
from .panda_probe import Fixture
from .panda_cell import interface
from .test_stream import events


class Binding(unittest.TestCase):
    def setUp(self):
        self.s=s=Fixture([dict(function=dict(name=k)) for k in ('move','read','workspace')])
        self.last=Event()
        self.receipt=dict(status='motion_completed',execution='ex',step=17)
        self.calls=[]
        self.owner=get_ident()
        def act(cid,k,args):
            self.assertEqual(get_ident(),self.owner)
            self.assertTrue(s.active_id)
            self.calls.append((cid,k,args))
            s.enter.set()
            self.assertTrue(self.last.wait(4))
            if isinstance(self.receipt,Exception):raise self.receipt
            if self.receipt['status']=='unknown':
                s.unknown=True
            return dict(self.receipt)
        s.actor=act

    def run_cell(self,code,*,late=False,bad='',cut=False,key_last=False):
        args=dict(code=code,key='k') if key_last else dict(key='k',code=code)
        src=json.dumps(args)
        pos=src.index('\\n')+2
        def data():
            yield from list(events(src[:pos]))[:-2]
            if not late:
                self.assertTrue(self.s.enter.wait(4))
                self.assertTrue(self.s.foundation.busy)
                self.assertFalse(self.s.saved)
            if not cut:
                yield from list(events(src[pos:]+bad))[3:-1]
            self.last.set()
            if not cut:
                yield b'data: [DONE]\n\n'
        return self.s.submit(1,data())[0]

    def test_live_read_actual_child_result_once(self):
        out=self.run_cell("x=call('move',n=3)\nx['step']+1")
        self.assertEqual([c[1:] for c in self.calls],[('move',dict(n=3))])
        self.assertEqual(out['output'],dict(result=18))
        self.assertEqual(self.s.saved,{'k':18})
        self.assertTrue(self.s.select('notebook_rpc')[0]['live'])
        self.assertEqual(len(self.s.select('prefix_sealed')),1)
        self.assertEqual(out['executed_components'][0]['execution'],'ex')
        self.assertLess(self.s.select('runtime_call')[0]['host_ns'],self.s.select('stream_end')[0]['finish_ns'])
        with self.assertRaises(ValueError):self.s.accept_cell('c',dict(key='k',code='pass'))

    def test_sealed_control_identical_actions(self):
        self.s.live_statements=False
        out=self.run_cell("x=call('move',n=3)\nx['step']+1",late=True)
        self.assertEqual(out['output'],dict(result=18))
        self.assertIsNone(self.s.select('notebook_rpc')[0]['live'])
        self.assertGreater(self.s.select('runtime_call')[0]['host_ns'],self.s.select('stream_end')[0]['completed_ns'])

    def test_key_after_code_defers(self):
        self.run_cell("x=call('move')\nx",late=True,key_last=True)
        self.assertFalse(self.s.select('program_open')[0]['early'])

    def test_unlisted_method_stops_before_suffix(self):
        out=self.run_cell("x=call('other')\ncall('move')",late=True)
        self.assertEqual(out['status'],'not_started')
        self.assertFalse(self.calls)

    def test_revoked_menu_at_dispatch(self):
        self.s.model_tools=[]
        out=self.run_cell("x=call('move')\nx",late=True)
        self.assertFalse(self.calls)
        self.assertEqual(out['status'],'not_started')

    def test_failure_after_execution(self):
        out=self.run_cell("x=call('move')\nimport os")
        self.assertEqual(out['status'],'partial')
        self.assertEqual(out['executed_components'][0]['execution'],'ex')
        self.assertFalse(self.s.saved)

    def test_unknown_drains_without_suffix_dispatch(self):
        self.receipt=dict(status='unknown',execution='ex')
        out=self.run_cell("x=call('move')\ncall('read')")
        self.assertEqual(out['status'],'unknown')
        self.assertTrue(self.s.foundation.isolated)
        self.assertEqual(len(self.calls),1)
        self.assertFalse(self.s.saved)

    def test_partial_cancel(self):
        self.receipt=dict(status='partial',execution='ex')
        out=self.run_cell("x=call('move')\ncall('move')")
        self.assertEqual(out['status'],'partial')
        self.assertEqual(len(self.calls),1)

    def test_disconnect_retains_receipt(self):
        with self.assertRaisesRegex(ValueError,'unfinished'):
            self.run_cell("x=call('move')\ncall('move')",cut=True)
        self.assertIsNotNone(self.s.prefix)
        self.assertEqual(self.s.select('runtime_call')[-1]['execution'],'ex')
        with self.assertRaisesRegex(RuntimeError,'unreconciled'):
            self.s.prepare_context({},0)

    def test_duplicate_key_in_suffix(self):
        with self.assertRaises(ValueError):
            self.run_cell("x=call('move')\nx",bad='{}')
        self.assertIsNotNone(self.s.prefix)
        self.assertEqual(len(self.calls),1)

    def test_reused_response_or_call(self):
        self.s.used.add('completion')
        with self.assertRaisesRegex(ValueError,'reused'):
            self.run_cell("x=call('move')\nx",late=True)
        self.assertFalse(self.calls)
        self.s.used.clear()
        self.s.seen.add('c')
        with self.assertRaisesRegex(RuntimeError,'unavailable'):
            self.run_cell("x=call('move')\nx",late=True)
        self.assertFalse(self.calls)

    def test_inflight_error(self):
        self.receipt=ValueError('lost')
        with self.assertRaisesRegex(ValueError,'lost'):
            self.run_cell("x=call('move')\ncall('move')")
        self.assertTrue(self.s.foundation.isolated)
        self.assertEqual(self.s.select('runtime_call')[-1]['stage'],'unknown')
        self.assertEqual(len(self.calls),1)

    def test_followup_only_deferred_on_terminal_isolation(self):
        self.assertFalse(self.s.defer_physical_followup(1,'next'))
        self.s.diagnostic={'receipt':{'status':'unknown'}}
        self.assertTrue(self.s.defer_physical_followup(2,'next'))
        deferred,=self.s.select('followup_deferred')
        self.assertFalse(deferred['delivered'])
        self.s.diagnostic=None
        self.s.unknown=True
        self.assertTrue(self.s.defer_physical_followup(3,'next'))

    def test_catalogue_is_body_derived(self):
        menu=self.s.model_tools
        base=dict(messages=[dict(role='system',content='safe')],tools=menu)
        wire,methods=interface(base)
        self.assertEqual(list(methods),['move','read'])
        self.assertEqual(len(menu),3)
        self.assertEqual(len(wire['tools']),1)
        self.assertTrue(wire['messages'][0]['content'].startswith('safe'))
        with self.assertRaises(ValueError):interface(dict(base,tools=menu+menu[:1]))
