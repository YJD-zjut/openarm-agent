"""Reconstruct audit-only directories from delta and db0311f original traces."""
from pathlib import Path
import json,hashlib,lzma,sys
from r01_mutations import checks
from r01_reconcile import load
def sha(b):
    return hashlib.sha256(b).hexdigest()

def build(folder,archive):
    delta=[]
    for p in sorted(folder.glob('*.json')):
        f=Path('runs')/json.loads(p.read_text())['run']
        old=folder.parent/'bound/release'/('probe2.json' if p.stem=='3302-0' else p.name)
        oldrun=json.loads(old.read_text())['run']
        t=f/'evaluation/trace.jsonl'
        assert t.read_bytes()==(Path('runs')/oldrun/'evaluation/trace.jsonl').read_bytes()
        ledger=next(f.glob('*.jsonl'))
        delta.append([p.stem,oldrun,f.name,sha(t.read_bytes()),ledger.name,
                      ledger.read_text(),(f/'evaluation/boundary.jsonl').read_text()])
    with lzma.open(archive,'xt') as stream:json.dump(delta,stream)

def restore(archive,runs,dest):
    with lzma.open(archive,'rt') as stream:items=json.load(stream)
    for key,old,new,expected,name,ledger,boundary in items:
        if not (old.isalnum() and new.isalnum() and Path(name).name==name and name.endswith('.jsonl')):
            raise ValueError('invalid path')
        trace=(runs/old/'evaluation/trace.jsonl').read_bytes()
        if sha(trace)!=expected:raise ValueError('original trace mismatch')
        f=dest/new
        f.mkdir(exist_ok=False)
        e=f/'evaluation'
        e.mkdir()
        (e/'trace.jsonl').write_bytes(trace)
        (e/'boundary.jsonl').write_text(boundary)
        (f/name).write_text(ledger)
        checks(f)

if __name__=='__main__':
    restore(*map(Path,sys.argv[1:]))
