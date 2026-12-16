"""Read-only audit of isolated witness folder, never grants motion."""
import json
from pathlib import Path


def reconcile(folder):
    paths=list(folder.glob('*.jsonl'))
    if len(paths)!=1:raise ValueError('ambiguous ledger')
    def read(p):return list(map(json.loads,p.read_text().splitlines()))
    history=read(paths[0])
    dispatch=[r['execution'] for r in history if r['kind']=='dispatch']
    worker=read(folder/'evaluation/boundary.jsonl')
    evidence=[r for r in history if r['kind']=='boundary']
    ids=['init']+dispatch
    if (len(set(ids))!=len(ids) or ids!=[r['receipt']['execution'] for r in worker]
        or dispatch!=[r['execution'] for r in evidence]):
        return 'unknown'
    start=0
    for i,r in enumerate(worker):
        v=r['receipt']
        if (start!=r['start'] or r['end']-start!=v['steps'] or
            r['width']!=25 or r['scans']!=25*v['steps'] or r['errors'] or
            r['revision']!='panda-bound-1' or v['status']=='unknown'):
            return 'unknown'
        if i:
            p=evidence[i-1]['proof']
            if (any(p[k]!=v[k] for k in ('execution','steps','status','stop_confirmed'))
                or p['revision']!=r['revision'] or p['first']!=(v['first'] or {}).get('reason')):
                return 'unknown'
        if (v['first'] or r['error']) and i!=len(worker)-1:return 'unexpected_dispatch'
        start=r['end']
    if len(read(folder/'evaluation/trace.jsonl'))!=start:return 'unknown'
    return 'matched_records_only'


if __name__=='__main__':
    import sys
    for path in sys.argv[1:]:
        try:print(path,reconcile(Path(path)))
        except (OSError,ValueError,TypeError,KeyError,IndexError):print(path,'unknown')
