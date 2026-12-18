import unittest,time,json
from pathlib import Path
from r03c import program,protocol
from r02_family import verify
class Tests(unittest.TestCase):
    def test_python(self):
        for code in ['import os','open("file")','saved.__class__','call.__globals__','eval("1")','exec("1")','exit()','while True: pass']:
            self.assertIn('error',program(code,{},None,time.monotonic()+5))
        seen=[]
        def refused(*args):
            seen.append(args)
            return dict(status='interrupted')
        self.assertEqual(program("for i in range(3): call('move')",{},refused,time.monotonic()+5)['stop']['status'],'interrupted')
        self.assertEqual(len(seen),1)
        self.assertEqual(program("result=saved['a']+2",dict(a=1),None,time.monotonic()+5)['result'],3)
    def test_config(self):
        cfg=dict(fixture14=3502,initial=0,r02_family='root6',r03=True,r02_hand=True)
        for extra in [{},{'bad':1},{'r03':False}]:
            if not extra:verify(Path('runs/cross14/3502/states.npy'),cfg,0,True,375)
            else:
                with self.assertRaises(ValueError):verify(Path('runs/cross14/3502/states.npy'),dict(cfg,**extra),0,True,375)
    def test_batch(self):
        for k,i in [('raw',7),('kept',16),('conditional',17)]:
            c=json.loads(Path(f'r03b_data/{k}4102/{i}.response').read_bytes())['choices'][0]
            self.assertTrue(all(a[1]!='invalid_batch' for a in protocol(c,None,spatial=True)))
            c['message']['tool_calls'][0]['function']['name']='move'
            self.assertTrue(all(a[1]=='invalid_batch' for a in protocol(c,None,spatial=True)))
    def test_actual_mixed(self):
        from r03c import Workspace
        def choice(i):return json.loads(Path(f'r03c_data/C11-3302/{i}.response').read_bytes())['choices'][0]
        self.assertEqual([t[1] for t in protocol(choice(7),None,spatial=True)],['detail','recall'])
        self.assertTrue(Workspace.text_call(None,choice(12)['message']['content']))
        self.assertFalse(Workspace.text_call(None,'Not sure.'))
