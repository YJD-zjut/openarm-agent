"""Developer-only physical decomposition; never read by the policy."""
import json,sys
from itertools import groupby
from pathlib import Path
from rua_r05.placement_windows import partition,placement
from rua_r05.signal_history import check,one

def segments(root):
    e=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
    check(e[-1]['kind']=='end','unfinished')
    rows=list(map(json.loads,(root/'evaluation/a11.jsonl').open()))
    k=one(i for i,t in enumerate(e) if t['kind']=='research_followup')
    results=[]
    for window,idx,sign in zip(partition(rows,e[:k],e[k:]),(19,21),(-1,1)):
        stats=placement(window,idx)
        def at(x):
            return [x['objects'][str(idx)]['xyz'][1], x['tcp'][1]]
        start=prev=at(window[0])
        seq=[]
        for key,g in groupby(window[1:],lambda x:x['key'][0]):
            tail=list(g)[-1]
            if key=='init':continue
            cmd=one(t['cmd'] for t in e if t['kind']=='dispatch' and t['execution']==key)
            end=at(tail)
            seq.append(dict(execution=key,command=cmd,t=tail['time'],terminal=tail['terminal'],
                object_tcp_y_m=end,dy_object_tcp_m=[y-x for y,x in zip(end,prev)]))
            prev=end
        check(abs(prev[0]-start[0]-stats['net_m'][1])<1e-10,'partition')
        results.append(dict(body=idx,start_object_tcp_y_m=start,segments=seq,
            signed_net_at_least_50mm=sign*stats['net_m'][1]>=.05,
            signed_from_first_high_at_least_50mm=None if stats['dy_since_high_m'] is None
                else sign*stats['dy_since_high_m']>=.05))
    return results
if __name__=='__main__': print(json.dumps(segments(Path(sys.argv[1])),indent=2,allow_nan=False))
