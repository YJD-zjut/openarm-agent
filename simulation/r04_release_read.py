"""After-run contact evidence. No controller, solver or changes to scoring."""
import gzip,json,sys
from pathlib import Path
from itertools import groupby
from r03g_ledger import audit


def read(tag):
    audit(tag,False)
    p=Path('r03c_data')/tag
    rows=list(map(json.loads,gzip.open(p/'a11.jsonl.gz')))
    selected=[r for r in rows if r['action']=='release' and not r['terminal']]
    def gap(r):return not r['objects']['19']['links'] and not r['fingers']
    unsupported=[r for r in selected if gap(r)]
    intervals=[]
    for valid,part in groupby(selected,key=gap):
        seq=list(part)
        if valid:intervals.append(dict(start_s=seq[0]['time'],last_s=seq[-1]['time'],samples=len(seq)))
    return dict(tag=tag,release_samples=len(selected),unobserved_support_samples=len(unsupported),
                intervals=intervals,min_clearance_m=min((r['objects']['19']['clearance'] for r in selected),default=None),
                limitation='Geometric relations only. No contact force or task-success inference.')


if __name__=='__main__':
    print(json.dumps([read(t) for t in sys.argv[1:]],indent=2))
