"""FS48 offline. Verify same-contact identity, not merely equal timestamps."""
from r03f_release_trace import report,root,json,gzip,sys
from rua_f.loads import channels

def pair(a,b):
    assert a['time']==b['solve_s'] and b['target']=='19' and b['frame']=='world'
    x=[r for r in a['pairs'] if 19 in r[2:4]]
    for p,c in zip(x,b['contacts'],strict=True):
        assert p[:6]+[p[7]]==[*c['geom'],*c['body'],c['gap_m'],c['point_m'],c['address']]
        sign=-1 if p[2]==19 else 1
        assert [sign*v for v in p[6]]==c['on_target_normal']
        assert (c['role']=='table')==(6 in p[:2] and 1 in p[2:4])
    assert (1 in a['objects']['19']['links'])==any(c['role']=='table' for c in b['contacts'])
    return len(x)

def read(tag):
    r=report(tag)
    d=root/tag
    def rows(f):return map(json.loads,gzip.open(d/f))
    segment=[]
    previous=None
    for a,b in zip((a for a in rows('a11.jsonl.gz') if not a['terminal']),rows('evaluation/loads.jsonl.gz'),strict=True):
        if a['action']=='release':
            if previous:
                assert previous['post_s']==b['solve_s'] and previous['post_vz']==b['pre_vz']
            n=pair(a,b)
            z=channels(b,[0,0,1]).tolist()
            segment.append(dict(time=a['time'],index=a['index'],count=n,table=z[1],hand=z[0],
                compression=z[3],vz=b['pre_vz'],gap=a['objects']['19']['clearance'],
                link=1 in a['objects']['19']['links'],balance=b['balance_N']))
        previous=b
    ids=[v['index'] for v in segment]
    assert ids==[[1+i//25,1+i%25] for i in range(len(ids))]
    def first(pred):return next((i for i,v in enumerate(segment) if pred(v)),None)
    zero=first(lambda v:v['table']==0)
    separated=first(lambda v:not v['link'])
    def compact(i):
        if i is not None:return segment[i]
    return dict(tag=tag,status=r['status'],samples=len(ids),pairs=sum(v['count'] for v in segment),
        max_balance_N=max(abs(v['balance']) for v in segment),min_table_N=min(v['table'] for v in segment),
        peak_up_mm_s=1000*max(v['vz'] for v in segment),first_zero=compact(zero),first_detach=compact(separated),
        zero_to_detach_ms=1000*(segment[separated]['time']-segment[zero]['time']) if None not in (zero,separated) else None,
        linked_zero_count=sum(v['link'] and v['table']==0 for v in segment),
        first=segment[0],last=segment[-1])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks required')
    for tag in sys.argv[1:]:print(json.dumps(read(tag),allow_nan=False))
