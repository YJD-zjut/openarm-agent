import json,unittest
from r03d_recall import examples

class Archive(unittest.TestCase):
    def test_unprivileged(self):
        records=examples()
        self.assertEqual(len({r['id'] for r in records}),4)
        self.assertEqual([r['effects'][-1]['status'] for r in records],
                         ['interrupted','motion_completed','unknown','motion_completed'])
        self.assertIsNone(records[2]['effects'][-1]['contacts'])
        for record in records:
            self.assertEqual(set(record),{'id','source','effects'})
            self.assertRegex(record['id'],r'^[0-9a-f]{32}$')
            for e in record['effects']:
                self.assertEqual(set(e),{'measurement','status','contacts','reason'})
                self.assertIn(e['reason'],('','contact_latch','ValueError'))
                if e['contacts'] is not None:
                    self.assertEqual(set(e['contacts']),{'opposed_recent','empty','supported'})
                    self.assertTrue(all(type(x) is bool for x in e['contacts'].values()))

    def test_historical_read_batch(self):
        from pathlib import Path
        from r03d_recall import Recall,Compare
        s=object.__new__(Recall)
        c=json.loads(Path('r03c_data/D31/1.response').read_bytes())['choices'][0]
        names=lambda cls:[name for _,name,_ in cls.parse_calls(s,c,None,spatial=True)]
        self.assertEqual(names(Compare),['invalid_batch']*2)
        self.assertEqual(names(Recall),['past_contact_records','surface_point'])
        for op in ('gripper','move','lower_until_support','workspace','execute_plan'):
            c['message']['tool_calls'][1]['function']['name']=op
            self.assertEqual(names(Recall),['invalid_batch']*2)

    def test_delivered(self):
        from pathlib import Path
        p=Path('r03c_data/D31')
        wire=json.loads((p/'3.wire.refs').read_bytes())
        call=json.loads((p/'2.response').read_bytes())['choices'][0]['message']['tool_calls'][0]
        receipt,=[json.loads(m['content']) for m in wire['messages'] if m.get('tool_call_id')==call['id']]
        self.assertEqual(receipt['records'],examples())
        self.assertTrue(receipt['historical'])

    def test_keep(self):
        from r03d_history_keep import keep
        from pathlib import Path
        def messages(i):
            return json.loads(Path(f'r03c_data/D31/{i}.wire.refs').read_bytes())['messages']
        full=messages(3)
        short=messages(7)
        self.assertEqual(keep(short,full[:2]),short)
        self.assertEqual(keep(short,full[:-1]),short)
        self.assertEqual(keep(full,full),full)
        extra=keep(short,full)
        self.assertEqual(extra[:3]+extra[4:],short)
        self.assertEqual(json.JSONDecoder().raw_decode(extra[3]['content'].partition('instruction. ')[2])[0]['record'],json.loads(full[-1]['content']))
        self.assertEqual(keep(short+[full[-1]],full),short+[full[-1]])
