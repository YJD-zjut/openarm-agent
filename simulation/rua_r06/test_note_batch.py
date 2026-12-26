"""R06 S015 H10-CR. Isolated parsing only; do not replace the registered entry."""
import json
from pathlib import Path
import unittest
from types import SimpleNamespace
from rua_r06.note_batch import NoteBatch
from rua_r06.test_pair import Full,choice


class Candidate(NoteBatch,Full):
    pass


def session():
    s=object.__new__(Candidate)
    s.unknown=s.diagnostic=s.readonly=False
    s.log=SimpleNamespace(inflight=False)
    s.seen=set()
    return s


class Notes(unittest.TestCase):
    def test_keep_order_and_payload(self):
        s=session()
        for items in ([('save_asset',dict(key='any',value={'x':[1]})),('preview_move',{})],
                      [('detail',dict(snapshot_id='s')),('save_asset',dict(key='any',value=False))]):
            for order in [items,items[::-1]]:
                parsed=s.parse_calls(choice(*order),dict(snapshot_id='s'),spatial=True)
                self.assertEqual([(n,a) for _,n,a in parsed],order)

    def test_exclusions(self):
        s=session()
        note='save_asset',dict(key='any',value=0)
        def reject(extra,obs='s'):
            calls=choice(note,('preview_move',{}),*extra)
            parsed=s.parse_calls(calls,dict(snapshot_id=obs) if obs else None,spatial=True)
            self.assertTrue(all(n=='invalid_batch' for _,n,_ in parsed))
        for n in ('move','execute_plan','gripper','workspace','observe','read_asset','follow_plan'):
            reject([(n,{})])
        reject([note])
        reject([('detail',dict(snapshot_id='another'))])
        reject([],None)
        for obj,field in [(s,'diagnostic'),(s,'unknown'),(s,'readonly'),(s.log,'inflight')]:
            setattr(obj,field,True)
            reject([])
            setattr(obj,field,False)
        s.seen.add('1')
        reject([])


def compare(root):
    from rua_r06.reconcile import check,lines
    from hashlib import sha256
    ledger=lines(next(root.glob('?'*32+'.jsonl')))
    check(ledger[-1]['kind']=='end','unfinished')
    for n in (2,23):
        s=session()
        wire=(root/f'{n}.wire').read_bytes()
        pre,=[e for e in ledger if e['kind']=='preflight' and e['turn']==n]
        check(sha256(wire).hexdigest()==pre['wire'],'wire')
        messages=json.loads(wire)['messages']
        snap,=[json.loads(m['content'][0]['text'])['snapshot'] for m in messages
               if m['role']=='user' and isinstance(m['content'],list) and
               m['content'][0].get('text','').startswith('{"snapshot":')]
        packet=json.loads((root/f'{n}.response').read_bytes())['choices'][0]
        expected=[(c['id'],c['function']['name'],json.loads(c['function']['arguments']))
                  for c in packet['message']['tool_calls']]
        prior=Full.parse_calls(s,packet,snap,spatial=True)
        check(all(k=='invalid_batch' for _,k,_ in prior),'prior')
        for cid,_,_ in expected:
            entry,=[e for e in ledger if e['kind']=='receipt' and e['call_id']==cid]
            check(entry['result']['status']=='not_started' and
                  entry['result']['output']['error']=='unsafe concurrent actions','original')
        check(s.parse_calls(packet,snap,spatial=True)==expected,'altered')
        print(n,[k for _,k,_ in expected],'preserved at parser only')


if __name__=='__main__':
    import sys
    compare(Path(sys.argv[1]))
