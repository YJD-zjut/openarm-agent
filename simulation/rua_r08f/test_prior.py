from copy import deepcopy
from unittest import TestCase
import json
from types import SimpleNamespace
from .prior import archive,scan
from .desktop import local_actor


class Earlier(TestCase):
    def setUp(self):
        self.hist=[dict(role='system',content='body'),dict(role='user',content='first')]
        self.refs={}

    def pair(self,tool,**values):
        cid='c'+str(len(self.refs))
        self.hist.extend([dict(role='assistant',content=None,tool_calls=[
             dict(id=cid,function=dict(name=tool,arguments='{}'))]),
             dict(role='tool',tool_call_id=cid,content=json.dumps(values))])
        self.refs[cid]=values
        return cid

    def test_live_receipt_and_clock_barrier(self):
        key=self.pair('segment',source=dict(camera='d415',snapshot_id='start'),results=['x'*800])
        self.assertEqual(archive(self.hist,self.refs),scan(self.hist,self.refs))
        self.hist.append(dict(role='user',content='second'))
        self.pair('place_on_support',status='stopped',reason='no route',attempt_id='a',operation_number=1)
        before=deepcopy((self.hist,self.refs))
        out=archive(self.hist,self.refs)
        self.assertEqual((self.hist,self.refs),before)
        self.assertEqual(out[:3]+out[4:],scan(self.hist,self.refs)[:3]+scan(self.hist,self.refs)[4:])
        ref=json.loads(out[3]['content'])
        self.assertEqual(ref['full_receipt'],key)
        self.assertEqual(ref['source']['camera'],'d415')
        a=local_actor(history='archive')
        a.runtime=SimpleNamespace(receipts=self.refs)
        read=a.call(None,'full_receipt',{'call_id':key},{})
        self.assertEqual(read['receipt'],before[1][key])
        self.assertTrue(read['historical'] and not read['executed'] and not read['action_snapshot'])

    def test_prior_unknown_partial_and_explicit_reads_survive(self):
        for v in [dict(execution_unknown=True),dict(status='in_flight'),
                  dict(partial=True),dict(halted=True),dict(execution_guard_state=dict(locked=True))]:
            self.pair('execute_pose',detail='x'*800,**v)
        self.pair('full_receipt',receipt='x'*800)
        self.pair('execute_pose',attempt_id='b',operation_number=2)
        self.assertEqual(archive(self.hist,self.refs),scan(self.hist,self.refs))


def recorded(path):
    from hashlib import sha256
    from .desktop import adapt,hashes
    read=lambda key:json.loads((path/key).read_bytes())
    ev=read('events.json')
    refs={k['id']:k['result'] for k in ev['calls']}
    q=read('18.request.json')
    hist=read('history.json')
    assert q['messages']==scan(hist,refs)
    prior=archive(hist,refs)
    assert len(prior)==len(q['messages']) and hashes(prior)==hashes(q['messages'])
    changed=[]
    for a,b in zip(prior,q['messages']):
        if a==b:
            continue
        assert a['role']==b['role']=='tool'
        k=json.loads(a['content'])['full_receipt']
        assert k==b['tool_call_id']==a['tool_call_id'] and k in refs
        changed.append(k)
    assert prior[-1]==q['messages'][-1]
    rows=[]
    for messages in [q['messages'],prior]:
        wire,d=adapt(dict(q,messages=messages))
        rows.append(dict(input=d['expected'],images=d['images'],template=d['template'],
                         output_capacity=wire['max_tokens'] if wire else None))
    return dict(run=path.name,turn=18,original_sha256=sha256((path/'18.request.json').read_bytes()).hexdigest(),
                indexed=changed,images=hashes(prior),rows=rows,generations=0)


if __name__=='__main__':
    from pathlib import Path
    import sys
    print(json.dumps(recorded(Path(sys.argv[1])),indent=1))
