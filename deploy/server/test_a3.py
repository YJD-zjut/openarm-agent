import json,unittest,tempfile
from pathlib import Path
from a3split import split
from a3data import link,read

class Tests(unittest.TestCase):
    def test_partition(self):
        s=split()
        def rows(keys):
            return [read(Path(__file__).parent/'fixturesA3'/str(2000+int(k[1:]))/'source.json') for k in keys]
        a,b=map(rows,s.values())
        for attr in ('index','swap'):
            self.assertFalse({(x['source'],x[attr]) for x in a}&{(x['source'],x[attr]) for x in b})
    def test_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            calls=[]
            def add(name,args,result):
                i=len(calls)
                calls.append(dict(schema=True,id=i,i=i,tool=name,result=result))
                fn=dict(name=name,arguments=json.dumps(args))
                (p/f'{i}.response.json').write_text(json.dumps(dict(choices=[dict(message=dict(tool_calls=[dict(id=i,function=fn)]))])))
            add('locate_object',{},dict(id='a'))
            add('locate_object',{},dict(id='b'))
            add('prepare_grasp_preview',dict(object_id='a'),dict(options=[dict(preview_id='p',width_m=.04,contact_m=[0,0,.02])]))
            add('execute_grasp_attempt',dict(preview_id='p'),dict(after={}))
            self.assertEqual(link(p,calls),(0,[40.,20.]))
            self.assertIsNone(link(p,calls[:2]+calls[3:]))
            self.assertIsNone(link(p,calls[1:])[0])
