"""FS48: compare commanded opening and measured joint coordinates, without simulation."""
from r03f_alignment import read,root,json,gzip,sys
import math

def timing(tag):
    a=read(tag)
    d=root/tag
    trace=list(map(json.loads,(d/'evaluation/trace.jsonl').read_bytes().splitlines()))
    rows=[x for x in map(json.loads,gzip.open(d/'a11.jsonl.gz')) if x['action']=='release' and not x['terminal']]
    start=round(rows[0]['time']/.05)
    assert start>0 and len(rows)==a['samples']
    def opening(state):return state[8]-state[9]
    bounds=[]
    for i,r in enumerate(rows):
        target=r['ctrl'][-2]-r['ctrl'][-1]
        assert math.isclose(target,min(.08,.0004*(i+1)),rel_tol=0,abs_tol=1e-12)
        if i%25==0:
            before=trace[start+i//25-1]['state']
            after=trace[start+i//25]
            assert before[0]==r['time'] and after['u'][-1]==-1
            bounds.append(dict(step=i//25+1,pre_m=opening(before),post_m=opening(after['state']),
                pad_offset_m=math.dist(*r['pads'])-opening(before),
                target_end_m=rows[i+24]['ctrl'][-2]-rows[i+24]['ctrl'][-1]))
    err=next((x for x in rows if x['error']),None)
    a.update(start_step=start,bounds=bounds)
    if err:
        a['at_alarm']=dict(index=err['index'],target_m=err['ctrl'][-2]-err['ctrl'][-1],
            pad_distance_m=math.dist(*err['pads']),tcp_dz_m=err['tcp'][2]-rows[0]['tcp'][2],
            fingers=err['fingers'])
    return a

if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks required')
    for tag in sys.argv[1:]:print(json.dumps(timing(tag),allow_nan=False))
