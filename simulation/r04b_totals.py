"""Offline R04-B ledger cross-check. Read sealed records only, never issue requests."""
import argparse
import json
from pathlib import Path
from r03g_ledger import audit,metrics

def reconcile(tag,bases):
    path=Path('r03c_data',tag+'-job.json')
    job=json.loads(path.read_bytes())
    rec=audit(tag,False)
    for key,value in rec.items():
        if key!='raw_bytes' and job['ledger'][key]!=value:
            raise ValueError((tag,key))
    size=job['ledger']['raw_bytes']
    if bases:
        from hashlib import sha256
        raw=next(base/rec['run'] for base in bases if (base/rec['run']).is_dir())
        n=0
        for name,h in json.loads((path.parent/tag/'files.json').read_bytes()).items():
            b=(raw/name).read_bytes()
            if sha256(b).hexdigest()!=h:raise ValueError((tag,name))
            n+=len(b)
        if size!=n:raise ValueError((tag,'size'))
    return dict(**{**rec,'raw_bytes':size},start=job['start'].splitlines()[0],exit=job['exit'].strip())

def totals(rows):
    return {k:sum(r.get(k,0) for r in rows) for k in metrics+['files','raw_bytes','missing_usage','failed_reported_tokens']}

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    p=argparse.ArgumentParser()
    p.add_argument('--local',type=Path,nargs='+')
    args=p.parse_args()
    groups={'free':[201,202,203,204], 'tasks':list(range(231,237)),
            'live_interrupted':[221],'live':list(range(241,249)), 'feedback':list(range(261,265)),
            'control':[*range(211,219),230,251,252]}
    ids=sorted(i for group in groups.values() for i in group)
    if len(ids)!=len(set(ids)):raise ValueError('duplicate')
    rows={i:reconcile(f'R04S{i}',args.local) for i in ids}
    probes=json.loads(Path('r04b_checks/probe.json').read_bytes())['rows']
    print(json.dumps(dict(physical_runs=totals(rows.values()),
          by_group={k:totals([rows[i] for i in group]) for k,group in groups.items()},
          separate_read_only=dict(requests=len(probes),tokens=sum(q['usage']['total_tokens'] for q in probes),
                                  seconds=sum(q['seconds'] for q in probes)),records=list(rows.values())),indent=1))
