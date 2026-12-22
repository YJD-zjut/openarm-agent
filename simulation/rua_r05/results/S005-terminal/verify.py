"""Read the selected original members only, no extraction or execution."""
import hashlib,json,tarfile
from pathlib import Path

base=Path(__file__).resolve().parent
f=base/'originals.tar.xz'
digest=lambda raw:hashlib.sha256(raw).hexdigest()
def check(cond):
    if not cond:raise ValueError('inconsistent selected originals')
with tarfile.open(f,'r:xz') as tar:
    files={}
    for m in tar:
        check(m.isfile() and m.name not in files)
        files[m.name]=tar.extractfile(m).read()
hashes={name:digest(data) for name,data in files.items()}
prior={}
for filename in ('S005-second-goal-physical.json','S005-closed-summary.json'):
    prior.update(json.loads((base.parent/filename).read_bytes())['hashes'])
check(all(hashes[k]==v for k,v in prior.items()))
ledger,=[k for k in hashes if len(k)==38 and k.endswith('.jsonl')]
events=list(map(json.loads,files[ledger].splitlines()))
check(events[-1]['kind']=='end' and events[-1]['unknown'] and events[-1]['locked'])
for i in (419,420,421):
    pre,=[e for e in events if e['kind']=='preflight' and e['turn']==i]
    check(pre['wire']==hashes[f'{i}.wire'])
def msg(n):return json.loads(files[f'{n}.response'])['choices'][0]['message']
call,=msg(419)['tool_calls']
args=json.loads(call['function']['arguments'])
row=json.loads(files['control/audit.jsonl'].splitlines()[-1])
check(files['evaluation/boundary.jsonl']==files['control/audit.jsonl'])
check(args['frame']=='world' and args['xyz_m']==row['cmd']['xyz'])
check((row['start'],row['end'])==(318,325))
check(json.loads(files['io.jsonl'].splitlines()[-1])['ready']=='READY 186')
reply,=[json.loads(m['content']) for m in json.loads(files['420.wire'])['messages']
        if m.get('tool_call_id')==call['id']]
check(reply['receipt']['execution']==row['receipt']['execution'] and reply['receipt']['status']=='unknown')
answer,=[e for e in events if e['kind']=='answer' and e['turn']==421]
check(msg(421)['content']==answer['text'])
print(json.dumps(dict(archive_sha256=digest(f.read_bytes()),size=f.stat().st_size,
        original_sha256=hashes,previously_published_hashes=len(prior),
        execution=row['receipt']['execution'],worker_errors=row['errors'],
        response_status=reply['receipt']['status'],scope='Selected original files only. No replay or reclassification.'),indent=2))
