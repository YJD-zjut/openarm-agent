import json
import unittest
from .archived_reads import current_replies
from .test_archived_reads import wire
from .prefix_layout import project,split_header,sized,StableDirectory,DUAL,SAVED,DETAIL


def packet(key='one',note='original',tools=False):
    header='contract'+DUAL+'[2]'+SAVED+json.dumps([key])+DETAIL+'[4, 5]'+' rules'
    ms=[dict(role='system',content=header),dict(role='user',content='task'),
        dict(role='user',content=[dict(type='text',text=note)])]
    if tools:ms.extend([dict(role='assistant',tool_calls=[dict(id='x')]),
                        dict(role='tool',content='{}',tool_call_id='x')])
    return dict(messages=ms,tools=['workspace'])


class Layout(unittest.TestCase):
    def test_indices_are_data_and_never_injected_in_receipts(self):
        w=packet(']'+DUAL+'[36]')
        h,data=split_header(w['messages'][0])
        self.assertEqual(h['content'],'contract rules')
        self.assertIn(DUAL+'[36]',data)
        self.assertIsNone(split_header(dict(role='system',content=DUAL+'12')))
        self.assertIsNone(split_header(dict(role='system',content=DUAL+'[true]')))
        p,a=project(w)
        t=packet('two',tools=True)
        held,b=project(t,a)
        self.assertEqual(held['messages'][:4],p['messages'])
        self.assertEqual(held['messages'][4:6],t['messages'][-2:])
        self.assertEqual(len(b.indices),2)
        both,c=project(packet('two',note='stale',tools=True),a)
        self.assertEqual(len(c.indices),1)
        self.assertNotIn(data,both['messages'][-1]['content'])

    def test_reserve_evicts_only_redundant_directory(self):
        _,a=project(packet())
        w=packet('next',tools=True)
        v,b,n=sized(w,a,lambda x:len(x['messages']),4102,0)
        self.assertEqual(len(b.indices),1)
        self.assertEqual(n,6)
        self.assertEqual(v['messages'][1:-1],w['messages'][1:])
        z,c,n=sized(w,a,lambda x:len(x['messages']),4101,0)
        self.assertIs(z,w)
        self.assertIsNone(c)
        self.assertEqual(n,5)

    def test_anchor_requires_same_delivered_messages(self):
        class Base:
            def delivery(self,w,r):pass
        class D(StableDirectory,Base):pass
        d=D()
        v,a=project(packet())
        for msg,r,expected in [(v,{},None),(packet(),{'choices':[1]},None),(v,{'choices':[1]},a)]:
            d.pending_directory=a
            d.delivery(msg,r)
            self.assertIs(d.directory_anchor,expected)

    def test_only_sensor_history_host_receive_time_normalized(self):
        s=dict(run='f'*32,body='Panda',evidence='sha256:'+'a'*64,step=5,sim_s=.25,
               capture_ns=42,received_ns=45,views={},state=dict(p=17))
        def keys(name='sensor_history',**overrides):
            w=wire(name=name,data=dict(status='read',source=dict(s,**overrides),action_snapshot=False))
            before=json.dumps(w)
            out=current_replies(w,capture_identity=True)
            self.assertEqual(json.dumps(w),before)
            return out
        self.assertEqual(keys(),keys(received_ns=46))
        self.assertNotEqual(keys('last_receipt'),keys('last_receipt',received_ns=46))
        for change in [dict(step=6),dict(run='d'*32),dict(evidence='sha256:'+'b'*64),
                       dict(state=dict(p=18)),dict(views=dict(angle=True)),dict(capture_ns=43),
                       dict(received_ns=41),dict(evidence=None),dict(body='Other')]:
            self.assertNotEqual(keys(),keys(**change))
