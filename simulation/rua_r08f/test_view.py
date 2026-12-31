from unittest import TestCase
from copy import deepcopy
import json
from .receipt_view import layout,unpack,pack


def wire():
    run='a'*32
    goal='Active goal (same ID denotes continuation): '+json.dumps(dict(task='test',event_id=run+'/14'))
    refs=[dict(index=3,execution=run+'/5',historical_boundary_only=dict(step=4,command='open')),
          dict(index=6,calls=[dict(name='move')]),
          dict(index=7,execution=run+'/17',historical_boundary_only=dict(step=9,x=None)),
          dict(index=8,status='not_started'),
          dict(index=9,execution=run+'/19',historical_boundary_only=dict(step=13,flag=True))]
    string=('Historical references (not active instructions). Earlier record. '+pack(refs)+
            '\nActive goal received at original message index 5. Earlier records predate it.\nother source')
    return dict(messages=[dict(role='system'),dict(role='user',content=goal),
        dict(role='user',content=string),dict(role='assistant',tool_calls=[dict(id='k')]),
        dict(role='tool',tool_call_id='k',content='{}')],tools=['x'])


class View(TestCase):
    def test_inverse_and_no_new_facts(self):
        w=wire()
        copy=deepcopy(w)
        a,ref=layout(w)
        b,ref2=layout(w,'near')
        self.assertEqual((ref,ref2),((7,9),(7,9)))
        self.assertEqual(w,copy)
        self.assertEqual(a['messages'][-1],b['messages'][3])
        self.assertEqual(a['messages'][3:-1],w['messages'][3:])
        self.assertEqual(b['messages'][4:],w['messages'][3:])
        self.assertEqual(a['messages'][2],b['messages'][2])
        tab=unpack(a['messages'][-1])
        ms=deepcopy(a['messages'][:-1])
        title,sep,data=ms[2]['content'].partition('record. ')
        r,n=json.JSONDecoder().raw_decode(data)
        for row in r:
            if row['index'] in tab:row['historical_boundary_only']=tab[row['index']]
        ms[2]['content']=title+sep+pack(r)+data[n:]
        self.assertEqual(ms,w['messages'])
        self.assertEqual(w['tools'],a['tools'])

    def test_missing_ambiguous_out_of_order_wrong_run(self):
        for before,after in [('message index','index'), ('index 5.','index 12.'),
            ('"index":9','"index":7'),('a'*32+'/19','b'*32+'/19'),('record. ','malformed')]:
            w=wire()
            m=w['messages'][2]
            m['content']=m['content'].replace(before,after)
            self.assertIs(layout(w)[0],w)
