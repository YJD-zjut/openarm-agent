"""Supplement only. Keep legacy score unchanged even on physically successful partial sequences."""
import gzip,json,sys
from r03f_evidence import root,events
from r01_a11_score import assess,SIDE
from r04a_pair_audit import review


def inspect(tag):
    p=root/tag
    old=review(tag)
    log=events(tag)
    if old['end']['locked'] or old['end']['unknown']:raise ValueError('isolated')
    boundaries=list(map(json.loads,(p/'control/audit.jsonl').read_bytes().splitlines()))
    if gzip.decompress((p/'boundary.jsonl.gz').read_bytes())!=(p/'control/audit.jsonl').read_bytes():raise ValueError('boundary')
    receipts={x['result']['execution']:x['result'] for x in log if x['kind']=='receipt' and x['result'].get('execution')}
    samples=list(map(json.loads,gzip.open(p/'a11.jsonl.gz')))
    terminals=[x for x in samples if x['terminal']]
    assert len(terminals)==len(boundaries)
    index=0
    partial=[]
    for i,(b,s) in enumerate(zip(boundaries,terminals)):
        assert b['start']==index and b['receipt']['status']=='segment_finished' and not b['errors']
        index=b['end']
        assert abs(s['time']-index*.05)<1e-8
        if i:
            r=receipts[b['receipt']['execution']]
            assert r['steps']==index
            if b['error']:
                assert b['error']=='endpoint_residual' and r['status']=='partial' and r['permission']=='new_check'
                partial.append(index)
            else:assert r['status']=='motion_completed'
        else:assert not b['error']
    k=0
    for s in samples:
        assert not s['error'] and abs(s['time']-k*.002)<1e-8
        k+=not s['terminal']
    assert k==25*index and index==old['resources']['steps']
    rows=samples[samples.index(terminals[0]):]
    result=assess(rows,'19')
    start=rows[-1]['time']
    for s in reversed(rows):
        ob=s['objects']['19']
        if (ob['links'] or ob['clearance']<=result['tolerance'] or
            ob['xyz'][2]-terminals[0]['objects']['19']['xyz'][2]<=.03 or
            {SIDE[g] for g,b,ok in s['fingers'] if b==19 and ok}!={0,1}):break
        start=s['time']
    return dict(tag=tag,legacy=old['outcome'],partial=partial,terminal_observation=result,
                opposed_free_above_30mm_s=rows[-1]['time']-start)


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([inspect(x) for x in sys.argv[1:]],indent=2))
