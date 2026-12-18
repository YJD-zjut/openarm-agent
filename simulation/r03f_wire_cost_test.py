import json, unittest,copy
from r03f_wire_cost import compact_records,root

class Format(unittest.TestCase):
    def test_equivalent(self):
        for tag in ('FS33','FS36','FS38','FS39'):
            for p in (root/tag).glob('*.wire.refs'):
                w=json.loads(p.read_bytes())
                saved=copy.deepcopy(w)
                v=compact_records(w)
                self.assertEqual(saved,w)
                for a,b in zip(w['messages'],v['messages'],strict=True):
                    if a==b:continue
                    if a['role']=='tool':
                        self.assertEqual(json.dumps(json.loads(b['content'])),a['content'])
                    else:
                        h,m,data=b['content'].partition('record. ')
                        rows,end=json.JSONDecoder().raw_decode(data)
                        self.assertEqual(h+m+json.dumps(rows)+data[end:],a['content'])
                    b['content']=a['content']
                self.assertEqual(w,v)
    def test_strings(self):
        m=dict(role='tool',content='{"s": "a   b", "x": 1.0}')
        w=compact_records(dict(messages=[m]))
        self.assertEqual(w['messages'][0]['content'],'{"s":"a   b","x":1.0}')
        self.assertEqual(compact_records(dict(messages=[dict(m,content='{"x": 1, "x": 2}')]))['messages'][0]['content'],'{"x": 1, "x": 2}')
