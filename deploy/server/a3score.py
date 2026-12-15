"""Compare complete physical runs by paired reset. No scoring of text as success."""
import json,sys,subprocess
from pathlib import Path
from a3split import split
from a3data import read
def score(path):
    assert (path/'exit-code').read_text().strip()=='0'
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=path,check=True)
    arm=(path/'arm').read_text().strip()
    rows=read(path/'labels.json')
    data=list(map(json.loads,(path/'outcomes.jsonl').read_text().splitlines()))
    keys=split()['collect' if arm=='collect' else 'eval']
    assert [x['key'] for x in data]==[x['key'] for x in rows]==keys
    first=set()
    strict=set()
    costs={k:0 for k in ('requests','tokens','steps','wall_s','request_s')}
    extra={}
    for row,a in zip(rows,data):
        k=a['key']
        assert row['trace']==a['trace_sha'] and row['source']==arm and a['source']=='self/Qwen3.5-4B/'+arm
        if a['strict']:strict.add(k)
        if a['actions'] and a['actions'][0].get('eligible_lift'):first.add(k)
        placed=next((c for c in a['actions'] if c.get('placed')),None)
        if placed:
            p=path/'a21/simulation/runs'/a['run']
            ev=read(p/'events.json')
            extra[k]=[c['tool'] for c in ev['calls'] if c['i']>placed['turn']]
        for c in costs:costs[c]+=a[c]
    print(json.dumps(dict(arm=arm,strict=len(strict),both=sum(set(keys[i:i+2])<=strict for i in range(0,16,2)),first=len(first),after_place=extra,costs=costs,eligible=[r['key'] for r in rows if r['eligible']],alerts=[r['key'] for r in rows if r.get('alert')])))
    return arm,(path/'commit').read_text(),[a['fixture_sha'] for a in data],strict,first
if __name__=='__main__':
    base=None
    for p in sys.argv[1:]:
        arm,rev,states,strict,first=score(Path(p))
        if arm=='collect':continue
        if base is None:
            assert arm=='base'
            base=rev,states,strict,first
        else:
            assert (rev,states)==base[:2]
            for title,b,a in [('task',base[2],strict),('first',base[3],first)]:
                print(title,'gained',sorted(a-b),'lost',sorted(b-a))
