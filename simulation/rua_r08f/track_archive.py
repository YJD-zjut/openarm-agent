"""F353. Replay only sealed image observations, not robot or agent calls."""
import os,json
from pathlib import Path
from .landing_archive import inspect


def study(tag):
    old=inspect(tag,history=True)
    new=inspect(tag,history=True,report_tracks=True)
    out=[]
    for a,b in zip(old['rows'],new['rows'],strict=True):
        assert a['views']==b['views'] and a['attempt']==b['attempt']
        before=(a['history'] or {}).get('changes',[])
        after=(b['history'] or {}).get('changes',[])
        extra=[v for v in after if v not in before]
        assert all(v in after for v in before)
        assert all('first_sample' in v for v in extra)
        out.append(dict(operation=b['operation'],samples=len(b['views']),original=before,
                        additional=extra,alerts=[w['evidence_id'] for w in b['views']
                        if w['status']=='new_surface_in_landing_area']))
    return dict(tag=tag,run=new['run'],rows=out)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert job.name=='R08OF353' and __debug__
    tags=('F326','F327','322','324','321','319','314','309','F329','332','336',
          '337','F344','F350','351','352')
    results=[]
    for tag in tags:
        result=study(tag)
        (job/(tag+'.json')).write_text(json.dumps(result,indent=1,allow_nan=False))
        results.append(result)
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),sources=results,
        scope='Fresh consecutive optical samples. Exact unchanged control-side evidence. '
              'Does not prove object identity, cause, contact or absence of other motion.'),
        indent=1,allow_nan=False))
