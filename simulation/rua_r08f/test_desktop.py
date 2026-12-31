"""No generation or body. Exercise the two control paths, including failures."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

from .desktop import local_actor, Desktop, Pilot
from rua_r08m.foundation.profile import configure
from rua_r08m.episode import HERE


class Local(TestCase):
    def test_exact_existing_profile_ignoring_missing_sam(self):
        w=configure(Pilot,lowering='encoder-ruckig',observations='stream',
                    feedback='visual',history='compact')
        base=w(task=(HERE/'relocate.txt').read_text().strip(),semantic_port=0)
        new=local_actor()
        a,b,c,t=base.setup()
        self.assertEqual(new.setup(),(a,[x for x in b if x['function']['name']!='segment_view'],c,t))
        self.assertEqual(base.system,new.system)
        self.assertEqual(base.writes,new.writes)
        self.assertEqual(base.sim_class,new.sim_class)
        self.assertNotIn('ContactClock',[k.__name__ for k in new.sim_class.__mro__])
        self.assertTrue(new.streamed and callable(new.local_clip))
        self.assertFalse(new.call(None,'segment_view',{},None)['executed'])
        self.assertEqual(new.initial_context,'compact')

    @patch('rua_r08f.desktop.adapt',return_value=({'max_tokens':20},{'expected':9}))
    @patch('rua_r08f.desktop.send_http')
    def test_wrong_usage_blocks_later_call(self,send,_):
        send.return_value=200,json.dumps(dict(model='qwen4',id='mock',usage={'prompt_tokens':8,
                    'completion_tokens':3,'total_tokens':11})).encode()
        q=dict(profile='openarm-g-native')
        with TemporaryDirectory() as path:
            d=Desktop(Path(path)/'req')
            self.assertEqual(d(q)['error'],'accounting_error')
            with self.assertRaises(RuntimeError):
                d(q)
            self.assertEqual(send.call_count,1)

    @patch('rua_r08f.desktop.adapt',return_value=(None,{'expected':32761}))
    @patch('rua_r08f.desktop.send_http')
    def test_long_request_not_dispatched(self,send,_):
        with TemporaryDirectory() as path:
            d=Desktop(Path(path)/'req')
            self.assertEqual(d(dict(profile='openarm-g-native'))['error'],'context_limit')
            send.assert_not_called()
