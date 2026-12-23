"""Read-only source and control-interval comparison; run from simulation."""
import sys,json
from pathlib import Path
from hashlib import sha256
from itertools import groupby
root=Path(sys.argv[1])
cases=json.loads(Path(__file__).with_name('runs.json').read_text())
def read(p,k):
    return (root/p/k).read_bytes().splitlines()
def audit(p):
    return list(map(json.loads,read(p,'control/audit.jsonl')))
def score(p,a):
    rec=a['receipt']
    rows=[x for x in map(json.loads,read(p,'evaluation/a11.jsonl')) if x['key'][0]==rec['execution']]
    assert rows[-1]['terminal'] and len(rows)==1+25*rec['steps']
    assert {b for _,b,ok in rows[0]['fingers'] if ok}=={21}
    assert [[x['index'],x['error']] for x in rows if x['error']]==a['errors']
    seq=rows[:-1]
    def table(x):return 1 in x['objects']['21']['links']
    def clear(x):return table(x) and not x['fingers']
    return dict(run=p,cmd=a['cmd'],status=rec['status'],steps=rec['steps'],first=rec.get('first'),
        max_gap_mm=max(x['objects']['21']['clearance'] for x in seq)*1000,
        table_absent_samples=[len(list(g)) for k,g in groupby(seq,table) if not k],
        table_no_fingers_suffix_samples=next((i for i,x in enumerate(reversed(seq)) if not clear(x)),len(seq)),
        terminal_clear=clear(rows[-1]),terminal_table=table(rows[-1]),
        sample_sha256=sha256(json.dumps([{k:x[k] for k in ('tcp','objects','fingers','time')} for x in seq],sort_keys=True).encode()).hexdigest())
for tag,(old,new,n,mode) in cases.items():
    source=audit(old)
    after=audit(new)
    i,=[i for i,a in enumerate(source) if a['start']==n]
    assert len(after)==i+1 and after[-1]['start']==n
    assert all(b['cmd']==a['cmd'] and b['end']==a['end'] and b['receipt']['status']==a['receipt']['status']=='segment_finished' for a,b in zip(source[:i],after))
    assert read(old,'evaluation/trace.jsonl')[:n]==read(new,'evaluation/trace.jsonl')[:n]
    assert after[-1]['cmd']==dict(grip=-1,release_control='zero_increment',release_continuity=mode)
    print(json.dumps(dict(tag=tag,prefix=n,original=score(old,source[i]),alternative=score(new,after[-1])),ensure_ascii=False))
def common(p):
    r=audit(p)[-1]['receipt']
    return [{k:x[k] for k in ('tcp','objects','time','fingers','pairs')} for x in
            map(json.loads,read(p,'evaluation/a11.jsonl')) if x['key'][0]==r['execution'] and not x['terminal']]
a,b=(common(cases[t][1]) for t in ('D162','D163'))
assert len(a)==150 and a==b[:len(a)]
print(json.dumps(dict(shared_release_samples=len(a),matched_fields=list(a[0]))))
