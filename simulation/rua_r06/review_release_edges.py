"""Offline S012/013 release audit. No counterfactual permissions or success labels."""
import json
from hashlib import sha256
from pathlib import Path
from r01_a11_guard import SIDE
from tarfile import open as archive_open


def check(ok,why):
    if not ok:raise ValueError(why)


def inspect(root):
    manifest={Path(n):h for h,n in (l.split() for l in (root/'originals.sha256').read_text().splitlines())}
    prefix,=[p.parent.parent for p in manifest if p.parts[-2:]==('control','audit.jsonl')]
    with archive_open(root/'subset.tar.xz') as archive:
        def read(name):
            key=prefix/name
            data=archive.extractfile(str(key)).read()
            check(sha256(data).hexdigest()==manifest[key],name)
            return list(map(json.loads,data.splitlines()))
        audits=read('control/audit.jsonl')
        frames=read('evaluation/a11.jsonl')
    result=[]
    for a in audits:
        if a['action']!='release':continue
        receipt=a['receipt']
        group=[x for x in frames if x['key']==[receipt['execution'],a['revision']]]
        check(len(group)==len(a['samples']) and group[-1]['terminal'],'coverage')
        bodies={b for x in group for _,b,_ in x['fingers']}
        check(len(bodies)==1,'ambiguous')
        body=bodies.pop()
        def describe(x):
            obj=x['objects'][str(body)]
            return dict(sample=x['index'],seconds=round(x['time'],6),
                        table=1 in obj['links'],sides=sorted({SIDE[g] for g,b,ok in x['fingers'] if ok}),
                        gap_mm=round(obj['clearance']*1000,6),fault=x['error'])
        for x,s in zip(group,a['samples']):
            check(x['index']==s[:2] and x['time']==s[2] and x['fingers']==s[3],'sample mismatch')
        rows=list(map(describe,group))
        i=next((j for j,x in enumerate(rows) if x['fault']),len(rows))
        check((receipt['first'] is None and i==len(rows)) or
              (i<len(rows) and receipt['first']['sample']==rows[i]['sample'] and
               receipt['first']['reason']==rows[i]['fault']),'first anomaly')
        result.append(dict(execution=receipt['execution'],body=body,cmd=a['cmd'],status=receipt['status'],
            samples=len(rows),before_fault_no_table=sum(not x['table'] for x in rows[:i]),
            before_fault_no_table_bilateral=sum(not x['table'] and len(x['sides'])==2 for x in rows[:i]),
            first_fault_context=rows[max(0,i-1):i+2] if i<len(rows) else [],
            later_table_sample_untrusted=next((x for x in rows[i+1:] if x['table']),None)))
    return result


if __name__=='__main__':
    import sys
    print(json.dumps({p:inspect(Path(p)) for p in sys.argv[1:]},indent=2))
