from pathlib import Path
import sys,json,hashlib
from rua_r04a.panda_files import archive

src=Path(sys.argv[1])
def run(rev,i):return src/rev/'r03c_data'/('R04S'+str(i))
def check(p,f):
    raw=(p/f).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==json.loads((p/'files.json').read_bytes())[f]
    return list(map(json.loads,raw.splitlines()))
for i in range(111,117):
    p=run('a95438c',i)
    fs,n,wire,data=archive(p)
    assert n==1
    c=json.loads((p/'candidate-1.json').read_bytes())
    w=wire(1)
    resp=json.loads((p/'1.response').read_bytes())
    call,=resp['choices'][0]['message']['tool_calls']
    assert [call['id'],call['function']['name'],json.loads(call['function']['arguments'])]==c['call']
    assert c['wire']==fs['1.wire'] and c['response_sha']==fs['1.response']
    b=data('boundary.jsonl')[-1]
    commands=[r['command'][-1] for r in check(p,'io.jsonl') if r.get('command')]
    assert commands[-1]['xyz']==commands[-2]['xyz']
    start=data('boundary.jsonl')[-2]['start']
    samples={a['step']:a for a in check(p,'clock.jsonl') if a['kind']=='sample'}
    print(i,c['source']['step'],c['call'][1:],start,b['end'],
          samples[b['end']]['eef'][0]-samples[start]['eef'][0])
p=run('fcb6d5d',121)
old=run('760046e',101)
tr=check(p,'evaluation/trace.jsonl')
assert len(tr)==135 and tr[:131]==check(old,'evaluation/trace.jsonl')[:131]
seq=archive(p)[3]('a11.jsonl')
print('121 first after matched prefix',next((a['index'],a['error'],a['fingers']) for a in seq if a['error']))
p=run('5975cee',102)
fs,n,wire,data=archive(p)
assert n==10
for i in range(1,n+1):wire(i)
log=list(map(json.loads,next(p.glob('????????????????????????????????.jsonl')).read_bytes().splitlines()))
assert log[-1]['locked'] and not log[-1]['unknown']
last=[a['execution'] for a in log if a['kind']=='dispatch'][-1]
r,=[a for a in log if a['kind']=='receipt' and a['result'].get('execution')==last]
assert r['result']['status']=='interrupted'
for i in range(1,n+1):
    if any(m.get('tool_call_id')==r['call_id'] and {k:json.loads(m['content'])['receipt'][k] for k in r['result']}==r['result'] for m in wire(i)['messages']):
        print('102 received',i,last,r['result']['status'],data('boundary.jsonl')[-1]['receipt']);break
else:raise AssertionError('missing receipt')

for i in range(111,117):
    p=run('a95438c',i)
    a=archive(p)[3]('a11.jsonl')
    states=[r for r in a if r['terminal']]
    log=list(map(json.loads,next(p.glob('????????????????????????????????.jsonl')).read_bytes().splitlines()))
    assert any(r['kind']=='decision' and r['intent']['call_id']=='observed_tail' for r in log)
    xyz=[r['objects']['19']['xyz'][0] for r in states[-3:]]
    print('target19',i,[r['time'] for r in states[-3:]],'shift_mm',1000*(xyz[1]-xyz[0]),'with_maintain_mm',1000*(xyz[2]-xyz[0]))
