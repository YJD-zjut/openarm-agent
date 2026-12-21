"""Read-only adjunct. Preserve the original strict score and both observation times."""
import gzip,json,sys,os
from pathlib import Path
from itertools import groupby
from rua_e.tasks import task


def timeline(p):
    load=lambda n:json.loads((p/(n+'.json')).read_bytes())
    cfg=load('config')
    idx=task(*cfg['case'].split('-'))[2]
    rows=[r for r in map(json.loads,gzip.open(p/'solve.jsonl.gz')) if r['target']=='block'+str(idx)]
    w=load('window')
    a,b=w['T1'],w['T2']
    if (not rows or rows[-1]['post_s']!=b['t'] or a['t']!=load('events')['sim_s']
            or any(u['post_s']!=v['solve_s'] for u,v in zip(rows,rows[1:]))):
        raise ValueError('incomplete_clock')
    def table_gap(r):
        return min((c['gap_m'] for c in r['contacts'] if c['role']=='table'),default=None)
    def violated(r):
        gap=table_gap(r)
        return gap is not None and gap<-.0015
    intervals=[]
    for yes,it in groupby(rows,key=violated):
        if yes:
            g=list(it)
            intervals.append([g[0]['solve_s'],g[-1]['post_s'],min(map(table_gap,g))])
    follow=[x for x in rows if x['solve_s']>=a['t']]
    return dict(run=p.name,legacy=load('layers')['termination'],
                clocks=[dict(phase=k,time_s=v['t'],locked=v['locked']) for k,v in [('decision',a),('follow',b)]],
                follow_interruption=w['interrupted'],follow_samples=len(follow),
                first_follow=follow[:1],table_gap_intervals_s_s_m=intervals,
                limitation='raw solver gap vs existing guard value, not a permission check or proof of damage')


if __name__=='__main__':
    for p in map(Path,sys.argv[1:]):
        r=timeline(p)
        Path(os.environ['R04_OUTPUT'],p.name+'.json').write_text(json.dumps(r,allow_nan=False))
        print(p.name,r['clocks'],r['follow_interruption'],r['follow_samples'],r['table_gap_intervals_s_s_m'][-2:])
