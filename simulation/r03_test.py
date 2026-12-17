import unittest
from r03_recover import resume
from r03_agent import Workspace
from types import SimpleNamespace as NS
from unittest.mock import Mock
class Contract(unittest.TestCase):
 def test_missing(self):
    self.assertEqual(resume([],'q')['status'],'unknown')
    e=dict(kind='receipt',call_id='q',result=dict(execution='x',status='partial'))
    self.assertEqual(resume([e],'q')['status'],'unknown')
    self.assertEqual(resume([dict(kind='dispatch',execution='x'),e],'q')['status'],'partial')
 def test_stale(self):
    s=object.__new__(Workspace)
    s.unknown=False;s.seen=set();s.log=Mock(inflight=False)
    s.current=lambda:dict(id='new',locked=False)
    s.source='self';s.event=Mock();s.snapshot=dict(snapshot_id='b')
    s.plans={'x':dict(state='old',snapshot='a')}
    self.assertEqual(s.actor('q','execute_plan',dict(ref='x'))['status'],'not_started')
    self.assertFalse(s.actor('r','inspect_plan',dict(ref='x'))['fresh'])

class Recovery(unittest.TestCase):
 def test_response_states(self):
    for status in ['not_started','running','partial','unknown','motion_completed']:
        events=[dict(kind='dispatch',execution='x'),dict(kind='receipt',call_id='a',result=dict(execution='x',status=status))]
        self.assertEqual(resume(events,'a')['status'],status)
        self.assertEqual(resume(events+events,'a')['status'],'unknown')
 def test_original_budget(self):
    from r03_context import shrink
    import json
    from pathlib import Path
    from r02_pack import restore
    from tempfile import TemporaryDirectory
    for k in ['base4102','plan4102']:
        with TemporaryDirectory() as d:
            restore(Path('r03_data')/k,Path(d))
            w=json.loads(max(Path(d).glob('*.wire'),key=lambda f:int(f.stem)).read_bytes())
            old=w['messages']
            new=shrink(old)
            self.assertEqual(new[:2],old[:2])
            self.assertEqual(new[-1],old[-1])
            self.assertLess(len(json.dumps(new)),len(json.dumps(old)))

class MissingImage(unittest.TestCase):
 def test_real_post_motion(self):
    import json
    from pathlib import Path
    s=object.__new__(Workspace)
    s.unknown=False;s.seen=set();s.log=Mock(inflight=False)
    s.current=lambda:dict(id='post',locked=False)
    s.source='self';s.event=Mock();s.snapshot=None
    s.plans={'old':dict(state='post',snapshot='a')}
    call=json.loads(Path('r03_data/compact4102/14.response').read_bytes())['choices'][0]['message']['tool_calls'][0]
    result=s.actor(call['id'],call['function']['name'],json.loads(call['function']['arguments']))
    self.assertEqual(result,dict(status='not_started',reason='observe for current depth'))
    self.assertEqual(s.actor('new','execute_plan',dict(ref='old'))['status'],'not_started')
