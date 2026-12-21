"""Post-answer only. Report measured outcomes, including partial transfers and uncertain stops."""
import gzip,json,sys,math
from r04b_tasks import CASES,Direct,register
from r04a_pair import PAIRS
from r04a_pair_audit import review
from r04a_terminal import inspect
from r03f_evidence import root
from r01_a11_score import SIDE

def motion(rows):
    start=next(i for i,r in enumerate(rows) if r['terminal'])
    rows=rows[start:]
    def pos(r,key='19'):return r['objects'][key]['xyz']
    initial,end=pos(rows[0]),pos(rows[-1])
    def held(r):
        return (not r['objects']['19']['links'] and r['objects']['19']['clearance']>0
            and {SIDE[a] for a,b,ok in r['fingers'] if b==19 and ok}=={0,1})
    high=[r for r in rows if held(r) and pos(r)[2]-initial[2]>.03]
    last=rows[-1]
    tail=[]
    for r in reversed(rows):
        if set(r['objects']['19']['links'])!={1} or any(b==19 for a,b,ok in r['fingers']):break
        tail.append(r)
    return dict(net_m=[e-i for e,i in zip(end,initial)],
        max_free_opposed_rise_m=max((pos(r)[2]-initial[2] for r in rows if held(r)),default=None),
        first_high_time_s=high[0]['time'] if high else None,
        dy_since_high_m=end[1]-pos(high[0])[1] if high else None,
        max_neighbor_shift_m=max(math.dist(pos(r,'21'),pos(rows[0],'21')) for r in rows),
        table_no_finger_s=last['time']-tail[-1]['time'] if tail else None,
        table_tail_drift_m=max((math.dist(pos(r),end) for r in tail),default=None),
        tcp_withdrawal_m=math.dist(last["tcp"],tail[-1]["tcp"]) if tail and high and tail[-1]["time"]>high[-1]["time"] else None,
        final_tcp_target_distance_m=math.dist(last['tcp'],end))

def score(tag):
    if tag not in PAIRS:register(tag)
    _,_,policy,key=CASES[tag]
    data=review(tag)
    for n in range(1,data['resources']['wires']+1):
        wire=json.loads((root/tag/f'{n}.wire.refs').read_bytes())
        assert any(t['function']['name']=='workspace' for t in wire['tools'])==(policy!=Direct)
    data.update(goal=key,workspace_available=policy!=Direct,observed=None)
    if not (data['end']['unknown'] or data['end']['locked']):
        data['terminal']=inspect(tag)
        with gzip.open(root/tag/'a11.jsonl.gz') as f:data['observed']=motion(list(map(json.loads,f)))
    return data

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([score(t) for t in sys.argv[1:]],indent=2,allow_nan=False))
