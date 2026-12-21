"""Independent scoring of revocable transfer requests. No policy-side imports."""
import gzip,json,math,sys
from r04_result import root, events, rows, SIDE
from r03g_ledger import audit


def score(tag):
    d=root/tag
    meta=audit(tag,False)
    log=events(tag)
    times=rows(d/'clock.jsonl')
    t={(r['kind'],r['step']):r['ns'] for r in times}
    result=dict(tag=tag,cost=meta,terminal=log[-1])
    consume=[e for e in log if e['kind']=='watch_consume']
    if not consume:return dict(result,verified=None)
    e,=consume
    n=e['step']
    hist=e['review']['history']
    assert len(hist)==meta['requests']
    sha=json.loads((d/'files.json').read_bytes())
    timeline=[]
    for i,row in enumerate(hist,1):
        p=json.loads((d/f'candidate-{i}.json').read_bytes())
        assert p['wire']==sha[f'{i}.wire'] and p['response_sha']==sha[f'{i}.response']
        j=row['source_step']
        assert p['source']['step']==j
        assert p['send_ns']<=p['response_ns']<=p['ready_ns']<=e['ns']
        if i>1:
            assert hist[i-2]['arg']['step']==j
            src=p['source']
            assert src['evidence']=='sha256:'+sha['tap.npz' if j==75 else f'frame-{j}.npz']
            assert src['capture_ns']<=src['received_ns']<=p['send_ns']
        timeline.append(dict(row,send_ns=p['send_ns'],response_ns=p['response_ns'],
                            capture_ns=p['source']['capture_ns'],publish_ns=t.get(('publish',j))))
    result.update(timeline=timeline,mode=e['mode'],handoff=n,consume_ns=e['ns'],
                  ready_minus_lift_ms=(hist[-1]['ready_ns']-t['sample',81])/1e6,
                  yielded=[x['step'] for x in times if x['kind']=='yield_hold'])
    if log[-1].get('unknown') or log[-1].get('locked'):return dict(result,verified=None)
    records=rows(d/'control/audit.jsonl')
    end=[r for r in map(json.loads,gzip.open(d/'a11.jsonl.gz')) if r['terminal']]
    assert len(records)==len(end) and all(not r['errors'] and not r['error'] for r in records)
    starts=[r['end'] for r in records]
    a=end[starts.index(n)]
    def pos(r):return r['objects']['19']['xyz']
    def held(r):
        return {SIDE[g] for g,b,ok in r['fingers'] if b==19 and ok}=={0,1} and not r['objects']['19']['links']
    following=[r for r in records if r['start']>=n]
    shifts=[r for r in following if 'hold_steps' not in r['cmd']]
    if shifts:
        cmd,=shifts
        assert hist[-1]['kind']=='shift' and cmd['start']==n
        result.update(first_input_ns=t['input',n+1],shift_end=cmd['end'],
                      shift_dx_mm=1000*(pos(end[starts.index(cmd['end'])])[0]-pos(a)[0]))
    result.update(transfers=len(shifts),terminal_dx_mm=1000*(pos(end[-1])[0]-pos(a)[0]),
                  held=[held(x) for x in (a,end[-1])],tail_motion_mm=1000*math.dist(pos(end[-2]),pos(end[-1])))
    return result


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([score(k) for k in sys.argv[1:]],indent=2))
