"""Offline self-review of the published evidence. No simulator or network."""
import json,hashlib,tempfile,gzip
from pathlib import Path
from r02e_audit import verify,rows,restore
from r01_a11_score import assess,extension
from r02_clock_check import check_steps

def check(root):
    ledger=json.loads((root/'ledger.json').read_bytes())
    for name,d in ledger.items():
        if 'source' in d:continue
        p=root/name
        verify(p)
        trace=list(rows(p/'evaluation/trace.jsonl'))
        assert len(trace)==d['steps']
        audit=list(rows(p/'control/audit.jsonl'))
        assert sum(a['receipt']['steps'] for a in audit)==len(trace)
        def load(k):return list(map(json.loads,gzip.decompress((p/(k+'.jsonl.gz')).read_bytes()).splitlines()))
        contact=load('a11')
        assert sum(not a['terminal'] for a in contact)==25*len(trace)
        for x,y in zip(contact,load('pairs'),strict=True):
            assert [x['key'],x['index'],x['terminal']]==y[:3] and abs(x['time']-y[3])<1e-9
        if d['verdict']=='short_hold':
            j=next(i for i,x in enumerate(contact) if x['terminal'])
            assert assess(contact[j:-126],'19')['reason']=='eligible'
            assert extension(contact[-127],contact[-126:],'19')=='short_hold'
            assert all(x['u']==[0]*7 for x in trace[-5:])
        for a in audit:
            if (a['cmd'] or {}).get('hold_steps'):
                assert all(t['u'][-1]==0 for t in trace[a['start']:a['end']])
        if name.startswith('D'):
            check_steps(list(rows(p/'clock.jsonl')),trace,audit)
        resp=sorted(p.glob('*.response'),key=lambda f:int(f.stem))
        assert len(resp)==d['requests'] and sum(json.loads(f.read_bytes())['usage']['total_tokens'] for f in resp)==d['tokens']
        with tempfile.TemporaryDirectory() as tmp:
            restore(p,Path(tmp))
            wire=json.loads((Path(tmp)/'1.wire').read_bytes())
            assert wire['model']=='qwen4' and wire['temperature']==0
            key=json.dumps(wire['messages'],ensure_ascii=False)
            if name.startswith('E'):
                assert ('Optional past simulation' in key)==(name[1]!='2')
                assert ('Gap and opposed' in key)==(name[1]=='3')
        print(name,len(trace),'verified')
if __name__=='__main__':check(Path('r02_evidence/E'))
