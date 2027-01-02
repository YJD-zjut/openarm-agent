"""Offline timing at the actual transition, independent of the candidate guard."""
from collections import defaultdict
import gzip,json
from io import BytesIO
from itertools import groupby
from math import dist
import numpy as np
from model import make
from plan import PADS
from .gap_audit import records


def intervals(stages,raw,m):
    by=defaultdict(list)
    pads={m.geom(p).id for p in PADS}
    for v in raw:
        if v['stage'] in ('close','lift'):
            by[v['target']].append(v)
    def describe(v):
        table=[c for c in v['contacts'] if c['role']=='table']
        sides=set(g for c in v['contacts'] if c['role']=='hand' for g in c['geom'] if g in pads)
        return dict(t=v['solve_s'],both=sides==pads,table=bool(table),
                    table_min_mm=1000*min((c['gap_m'] for c in table),default=0.),
                    foreign=any(c['role'] not in ('table','hand') for c in v['contacts']))
    rows=[]
    for i,s in enumerate(stages):
        if s['label']!='lift' or not i or stages[i-1]['label']!='close':continue
        c=stages[i-1]
        time=s['initial_time']
        assert time==c['finished_time']
        for name,track in by.items():
            prior=[x for x in track if c['initial_time']<=x['solve_s']<time]
            if not prior or not describe(prior[-1])['both']:continue
            after=[x for x in track if time<=x['solve_s']<s.get('finished_time',float('inf'))]
            all_rows=prior+after
            assert after and all(abs(a['post_s']-b['solve_s'])<1e-9 for a,b in zip(all_rows,all_rows[1:]))
            a,b=map(lambda xs:list(map(describe,xs)),(prior,after))
            witness=[x for x in a if x['both'] and x['table']]
            xs=[x for x in b if x['table']]
            flags=[dict(in_table=k,samples=len(list(g))) for k,g in groupby(b,lambda x:x['table'])]
            # These are positional differences only. The runtime rigid-offset
            # test also rotates the arm. It must be checked in the paired run.
            rows.append(dict(stage=i,name=name,start_s=time,closed_ms=len(prior),lift_ms=len(after),
                last_closed_ms=a[-12:],prior_bilateral_table_ms=len(witness),
                last_observed_before_ms=round((time-witness[-1]['t'])*1000) if witness else None,
                pattern=flags,first=after[0]['xyz_m'],end=after[-1]['xyz_m'],
                pre_to_last_xyz_mm=1000*dist(after[0]['xyz_m'],after[-1]['xyz_m']),
                pre_to_last_tcp_mm=1000*dist(after[0]['tcp_m'],after[-1]['tcp_m']),
                table_contact_samples=len(xs),min_table_gap_mm=min((x['table_min_mm'] for x in xs),default=None),
                non_bilateral_ms=sum(not x['both'] for x in b),
                foreign_ms=sum(x['foreign'] for x in b),
                endpoint=b[-1],finished='finished_time' in s))
    return rows


def scan(tag):
    h,p,get=records(tag)
    m=make(json.loads(get('config.json')))
    stages=json.loads(get('stages.json'))
    with gzip.GzipFile(fileobj=BytesIO(get('solve.jsonl.gz'))) as f:
        rows=intervals(stages,map(json.loads,f),m)
    return dict(tag=tag,source=p.name,termination=h['termination'],instances=rows)


def review(tag):
    """Separate the new support-policy witness from overall task success."""
    h,p,get=records(tag)
    assert __debug__ and h['binding']['geometry'] in ('departure','clearance','inspection','observed')
    x=scan(tag)
    for row in x['instances']:
        matches=[json.loads(get(f.name)) for f in p.glob('liftoff-*.json')]
        eligible=[g for g in matches if g['target']==row['name'] and g['start_s']==row['start_s']]
        if not eligible:
            row['transition']=None
            continue
        g,=eligible
        assert any(o['attempt']==g['operation'] and o['tool']=='execute_grasp_attempt' for o in h['controller'])
        if row['finished']:
            assert (g['samples']==row['lift_ms'] and len(g['touches'])==row['table_contact_samples']
                and (g['opposition_lost_s'] is None)==(row['non_bilateral_ms']==0)
                and abs(g['end_s']-g['start_s']-.001*g['samples'])<1e-8)
        row['transition']=dict(g,would_hit_old_table_test=bool(not g['original_support'] and g['touches']))
    return x


if __name__=='__main__':
    assert __debug__
    print(json.dumps(dict(cases=[scan(x) for x in ('240','250','271','278','281','287')],
        scope='Contacts at solve time. No action, no force or inference of support. No exact latch estimate from a 10-ms export.'),
        allow_nan=False,indent=1))
