"""F384. Existing, hash-bound positive changes and same-pose holds. No commands."""
import json,os
from pathlib import Path
from time import perf_counter
from .snapshot_wait import changed,projected
from .landing_depth import LandingDepth,prior,read_anchor,validate
from .landing_archive import inputs,frame,pixels
from .carry_change import AREA_STOP


def photo(p,get,key):
    for suffix in ('.json','d415.png','d415.npy'):get(key+suffix)
    f,t=frame(p,key)
    m=json.loads(get(key+'.json'))
    assert m['run_id']==p.name and m['sim_time']==t and m['snapshot_id']==key
    return f,t,m['tcp_pose']['T_base_tcp'],m['operation_number']


def compare(p,get,sid,later,key,when,T,xy):
    stages,ops=[json.loads(get(k+'.json')) for k in ('stages','operations')]
    old,at,start,n=photo(p,get,sid)
    assert at<when
    src=prior(ops[:n],stages,at)
    if not src:return dict(unavailable='wrist')
    region=read_anchor(get,p.name,*src)
    if not region:return dict(unavailable='wrist_boundary')
    now=perf_counter()
    first=changed(old,later,xy,projected(src,region,T))
    first_ms=(perf_counter()-now)*1000
    goal=validate(T).copy()
    goal[:2,3]=xy
    now=perf_counter()
    observer=LandingDepth(old,sid,at,start,goal,src[1]['actual_tcp'],*region)
    alt=observer.observe(later,key,when,T)
    second_ms=(perf_counter()-now)*1000
    return dict(first=first,first_ms=first_ms,filter_ms=second_ms,source=sid,later=key,
                from_s=at,to_s=when,xy=xy,ceiling_mm=alt['ceiling_mm'],transfer=alt['status'],
                inner=alt['interior_cells'],cells=alt['shared_cells'],level=alt['table_cells'])


def run(job):
    h,p,get=inputs('F383')
    holds=[]
    for pair,op in zip(h['samples'],(h['operations'][2],h['operations'][3]),strict=True):
        f,t,T,n=photo(p,get,pair['after'])
        assert n==photo(p,get,pair['before'])[3]
        holds.append(compare(p,get,pair['before'],f,pair['after'],t,T,op['goal_xy']))
    cases=[]
    for tag in ('351','352','357','358','370','371','376','380','381'):
        h,p,get=inputs(tag)
        for c in h['landing']['carries']:
            if not c.get('samples'):continue
            x=c['samples'][-1]
            key=x['evidence_id']
            for file in ('source.json','d415.npz','d415.png'):get('feedback/'+key+'/'+file)
            f,meta=pixels(p,key)
            assert meta['public']['sim_s']==x['sim_s'] and meta['call_id']==c['cid']
            row=compare(p,get,x['anchor'],f,key,x['sim_s'],meta['T_base_tcp'],c['xy'])
            cases.append(dict(tag=tag,op=c['operation'],stop=c['reason']==AREA_STOP,
                              status=c['status'],**row))
    return dict(job=job.name,code=(job/'code').read_text().strip(),holds=holds,cases=cases,
                scope='F383 passive photos at the two actual goal XY. Separately stress the same '
                      'reader with moving arms in the fixed D415 view. Last carry '
                      'frame includes the arm itself. Prior stop is a comparator, not ground truth.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF384'
    print(json.dumps(run(job),indent=1,allow_nan=False))
