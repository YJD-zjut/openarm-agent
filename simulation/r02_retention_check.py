"""Offline verification of J05, on the portable Git extracts after wire restoration."""
import json, hashlib, tempfile
from pathlib import Path
from r02_pack import restore
from r02_core_trial_audit import audit_turn

def check(root):
    rows=lambda f:[json.loads(l) for l in (root/f).read_text().splitlines()]
    hashes=json.loads((root/'files.json').read_text())
    for f in root.rglob('*'):
        if f.is_file() and f.name!='files.json' and f.suffix!='.refs':
            assert hashlib.sha256(f.read_bytes()).hexdigest()==hashes[str(f.relative_to(root))]
    events=rows(next(root.glob('?'*32+'.jsonl')).name)
    offers=[e for e in events if e['kind']=='core_offer']
    assert len(offers)==len(list(root.glob('*.response')))==len(list(root.glob('*.refs')))>0
    with tempfile.TemporaryDirectory() as tmp:
        restore(root,Path(tmp))
        tokens=0
        for n,e in enumerate(offers,1):
            raw=(Path(tmp)/f'{n}.wire').read_bytes()
            assert e['turn']==n and e['wire_sha256']==hashlib.sha256(raw).hexdigest()
            assert e['offered']==[] and list(e['omitted'].values())==['same_layout_family']
            assert b'Prior-session observations' not in raw
            for key in e['omitted']:assert key.encode() not in raw
            a=audit_turn(raw,(root/f'{n}.response').read_bytes(),events,turn=n)
            tokens+=a['usage']['total_tokens']
            print(n,[c['name'] for c in a['choices']])
    r=rows('control/audit.jsonl')[-1]['receipt']
    assert r['status']=='interrupted' and r['first']['reason']=='unbound'
    print(root.name,tokens,len(rows('evaluation/trace.jsonl')),r)
if __name__=='__main__':
    for f in ('3302','4102'):check(Path('r02_evidence/J05')/f)
