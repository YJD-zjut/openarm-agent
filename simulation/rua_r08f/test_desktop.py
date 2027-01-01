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

    def test_only_opted_in_visual_reader(self):
        from .desktop import adapt,read_profile
        from rua_r08m.foundation.context import visual_wire
        base=dict(profile='openarm-g-native',temperature=0,reasoning_effort='low',model='qwen4')
        image=dict(type='image_url',image_url=dict(url='data:image/png;base64,QQ=='))
        draft=visual_wire(base,[], 'move',{}, {},[image,image])
        self.assertTrue(read_profile(draft))
        with patch('rua_r08f.desktop.count',return_value=200) as counter:
            self.assertEqual(adapt(draft)[0]['reasoning_effort'],'low')
            light=dict(draft,reasoning_effort='none')
            self.assertEqual(adapt(light,light_visual=True)[0]['reasoning_effort'],'none')
            with self.assertRaises(ValueError):adapt(light)
            with self.assertRaises(ValueError):adapt(draft,light_visual=True)
            with self.assertRaises(ValueError):adapt(dict(light,tools=[{}]),light_visual=True)
            with self.assertRaises(ValueError):adapt(dict(light,messages=[]),light_visual=True)
            actor=dict(draft,tools=[{}])
            self.assertEqual(adapt(actor,light_visual=True)[0]['reasoning_effort'],'low')
            self.assertTrue(counter.called)
        with self.assertRaises(ValueError):local_actor(feedback='samples',light_visual=True)
        self.assertEqual(local_actor(light_visual=True).setup(),local_actor().setup())
