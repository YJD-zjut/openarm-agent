"""Use both live parser output and archived representation. No model calls."""
from pathlib import Path
import json,sys
from hashlib import sha256
from r01_a11 import validate_batch
from rua_r05.review_exchange import attach
from rua_r05.receipt_results import analyze
from rua_r05.signal_history import one, check
from rua_r05.signal_results import summarize
from r04a_watch import path
from r04_event import read_live

base=Path(sys.argv[1])
a=one(summarize(base,{'R05D050':('cue','live')}))
a['verified']=analyze(base/'runs'/a['run'],False)
p=Path((base/'runs/r05-jobs/R05D051.log').read_text().splitlines()[0])
packet=json.loads((p/'candidate-1.json').read_bytes())
choice=one(json.loads((p/'1.response').read_bytes())['choices'])
parsed,=validate_batch(choice,{})
check(type(parsed)==tuple and list(parsed)==packet['call'] and parsed!=packet['call'],'legacy mismatch')
src=read_live(path(p,20),p.name)
wire={'messages':[{'role':'user','content':'unit placeholder'}]}
before=attach(p,wire,packet,2,src)
after=attach(p,wire,dict(packet,call=parsed),2,src)
check(before==after,'runtime differs')
ledger=one(p.glob('?'*32+'.jsonl'))
e=list(map(json.loads,ledger.open()))
check(e[-1]['kind']=='end' and not any(e[-1][k] for k in ('unknown','locked')),'cleanup')
check(len(list(p.glob('*.wire')))==len(list(p.glob('*.response')))==1,'requests')
control=list(map(json.loads,(p/'control/audit.jsonl').open()))
check(control[-1]['end']==81 and not any(i['kind']=='watch_consume' for i in e),'no shift')
print(json.dumps(dict(completed=a,interrupted=dict(run=p.name,original=packet['call'],
 live_type=type(parsed).__name__,stored_type=type(packet['call']).__name__,root_tokens=packet['spent'],
 steps=81,end=e[-1],hashes={str(k.relative_to(p)):sha256(k.read_bytes()).hexdigest()
 for k in (ledger,p/'1.wire',p/'1.response',p/'candidate-1.json',path(p,20),p/'control/audit.jsonl')})),indent=2))
