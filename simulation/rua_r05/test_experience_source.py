import hashlib,json,tempfile,unittest
from pathlib import Path
from rua_r05.experience_source import delivered,export
from rua_r05.memory import Memory


class Sources(unittest.TestCase):
    def episode(self,base):
        root=base/('a'*32);root.mkdir()
        call=dict(id='native',type='function',function=dict(name='move',arguments='{"frame":"world"}'))
        reply=dict(status='unknown',reason='source coverage unknown')
        first=dict(model='qwen4',messages=[],tools=[dict(function=dict(name='move'))])
        second=dict(model='qwen4',messages=[dict(role='assistant',tool_calls=[call]),
            dict(role='tool',tool_call_id='native',content=json.dumps(reply))])
        for n,v in [(1,first),(2,second)]:
            (root/f'{n}.wire').write_text(json.dumps(v))
        for n,msg in [(1,dict(tool_calls=[call])),(2,dict(content='Uncertain'))]:
            (root/f'{n}.response').write_text(json.dumps(dict(model='qwen4',choices=[dict(message=msg)])))
        events=[dict(kind='start',body='Panda.sim')]
        for n in (1,2):
            digest=hashlib.sha256((root/f'{n}.wire').read_bytes()).hexdigest()
            events.extend([dict(kind='preflight',turn=n,wire=digest),
                dict(kind='delivery',accepted_response=True,wire=digest)])
        events.append(dict(kind='end',unknown=True))
        (root/('b'*32+'.jsonl')).write_text(''.join(json.dumps(v)+'\n'for v in events))
        return root,reply

    def test_unknown_feedback_is_raw_and_retrievable_not_promoted(self):
        with tempfile.TemporaryDirectory()as td:
            base=Path(td);root,reply=self.episode(base);out=base/'separate.jsonl'
            row=export(root,1,'native',out)
            self.assertEqual(row['value']['content']['feedback'],reply)
            self.assertEqual(row['value']['verification'],'unverified')
            found=Memory(out).query('move',dict(body='other',noise='unobserved'))['results'][0]
            self.assertEqual(found['condition_comparison'],dict(body='different',noise='unknown'))
            self.assertEqual(found['applicability'],'not established')
            with self.assertRaises(FileExistsError):export(root,1,'native',out)
            with self.assertRaises(ValueError):export(root,1,'native',root/'memory.jsonl')

    def test_changed_or_missing_wire_never_creates_output(self):
        with tempfile.TemporaryDirectory()as td:
            base=Path(td);root,_=self.episode(base);out=base/'no-output'
            p=root/'2.wire';p.write_text(p.read_text()+' ')
            with self.assertRaisesRegex(ValueError,'unbound'):export(root,1,'native',out)
            self.assertFalse(out.exists())

    def test_undelivered_call_and_open_episode_not_experiences(self):
        with tempfile.TemporaryDirectory()as td:
            root,_=self.episode(Path(td))
            with self.assertRaisesRegex(ValueError,'exact call'):delivered(root,1,'foreign')
            p=next(root.glob('?'*32+'.jsonl'));p.write_bytes(b'\n'.join(p.read_bytes().splitlines()[:-1])+b'\n')
            with self.assertRaisesRegex(ValueError,'closed'):delivered(root,1,'native')

    def test_nonfinite_feedback_is_rejected_before_output_creation(self):
        with tempfile.TemporaryDirectory()as td:
            base=Path(td);root,_=self.episode(base);out=base/'no-output'
            p=root/'2.wire';old_digest=hashlib.sha256(p.read_bytes()).hexdigest();wire=json.loads(p.read_bytes())
            wire['messages'][1]['content']='{"value":NaN}'
            p.write_text(json.dumps(wire))
            ledger=next(root.glob('?'*32+'.jsonl'))
            events=list(map(json.loads,ledger.read_text().splitlines()))
            for event in events:
                if event.get('wire')==old_digest:
                    event['wire']=hashlib.sha256(p.read_bytes()).hexdigest()
            ledger.write_text(''.join(json.dumps(e)+'\n'for e in events))
            with self.assertRaises(ValueError):export(root,1,'native',out)
            self.assertFalse(out.exists())

    def test_unaccepted_missing_or_ambiguous_delivery_never_creates_output(self):
        for mode in ('false','missing','duplicate','wrong_wire','numeric_truth','late'):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory()as td:
                base=Path(td);root,_=self.episode(base);out=base/'no-output'
                ledger=next(root.glob('?'*32+'.jsonl'))
                events=list(map(json.loads,ledger.read_text().splitlines()))
                receipt=next(e for e in events if e['kind']=='delivery')
                if mode=='false':receipt['accepted_response']=False
                elif mode=='missing':events.remove(receipt)
                elif mode=='duplicate':events.insert(events.index(receipt)+1,dict(receipt))
                elif mode=='wrong_wire':receipt['wire']='foreign'
                elif mode=='late':events.remove(receipt);events.insert(-1,receipt)
                else:receipt['accepted_response']=1
                ledger.write_text(''.join(json.dumps(e)+'\n'for e in events))
                with self.assertRaisesRegex(ValueError,'acceptance'):export(root,1,'native',out)
                self.assertFalse(out.exists())
