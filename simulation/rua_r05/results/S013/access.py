"""S013 only. Verify actual denials and isolate missing historical files."""
from pathlib import Path
import json,sys,subprocess,tempfile,os
from hashlib import sha256
from rua_r05.signal_history import check,one
from rua_r05.workspace import Session
from r03b_keep import effects

run=Path(sys.argv[1])
rows=[]
for n in (105,138,141,166):
    raw=(run/f'{n}.response').read_bytes()
    after=(run/f'{n+1}.wire').read_bytes()
    c=one(json.loads(raw)['choices'])
    failed=[]
    for t in c['message']['tool_calls']:
        v=json.loads(one(m for m in json.loads(after)['messages'] if m.get('tool_call_id')==t['id'])['content'])
        if v['status']=='not_started':
            failed.append(dict(id=t['id'],name=t['function']['name'],reason=v.get('reason') or v['output']['error'],error=v.get('history_error')))
    if n==138:
        check(one(failed)['name']=='closure_history' and failed[0]['error']=='ValueError','closure')
    else:
        check(len(failed)==3 and all(i['reason']=='unsafe concurrent actions' for i in failed),'batch')
        parsed=object.__new__(Session).parse_calls(c,None,spatial=True)
        check([(i,k)for i,k,a in parsed]==[(f['id'],f['name'])for f in failed],'parser')
    rows.append(dict(turn=n,failed=failed,response=sha256(raw).hexdigest(),next_wire=sha256(after).hexdigest()))
def git(*args):return subprocess.check_output(['git',*args])
check(git('show','dbab4575:simulation/r03b_keep.py')==Path('r03b_keep.py').read_bytes(),'reader drift')
files={}
for tag in ('base4102','read4102'):
    f=one((Path('r02_evidence/E')/tag).glob('?'*32+'.jsonl'))
    content=git('show',f'dbab4575:simulation/{f}')
    check(f.read_bytes()==content,'archive drift')
    files[str(f)]=content
cwd=Path.cwd()
with tempfile.TemporaryDirectory() as tmp:
    try:
        os.chdir(tmp)
        try:effects()
        except ValueError as e:missing=str(e)
        else:raise ValueError('missing source not reproduced')
        for name,data in files.items():
            p=Path(name)
            p.parent.mkdir(parents=True)
            p.write_bytes(data)
        refs=effects()
    finally:os.chdir(cwd)
print(json.dumps(dict(rows=rows,missing=missing,restored=[r['execution'] for r in refs],
    files={k:sha256(v).hexdigest() for k,v in files.items()},scope='No live restoration. These are unrelated historical closure examples, not current grasp evidence.'),indent=2))
