"""Offline join. Never use privileged fields as policy inputs."""
from pathlib import Path
from collections import Counter
import json,sys
import numpy as np
R=Path('runs')
def read(p):return json.loads(p.read_text())
def lines(p):return list(map(json.loads,p.read_text().splitlines()))
def main(group):
    stats=Counter()
    data=[]
    for row in lines(R/(group+'.audit.jsonl')):
        p=R/row['run']
        ev=read(p/'events.json')
        u=[r['usage'] for r in ev['requests'] if r.get('usage')]
        r=dict(requests=len(ev['requests']),usage_missing=len(ev['requests'])-len(u),
               calls=len(ev['calls']),invalid=sum(not t['schema'] for t in ev['calls']),
               prompt=sum(x['prompt_tokens'] for x in u),output=sum(x['completion_tokens'] for x in u),
               cached=sum((x.get('prompt_tokens_details') or {}).get('cached_tokens',0) for x in u),
               reasoning=sum((x.get('completion_tokens_details') or {}).get('reasoning_tokens',0) for x in u),
               model=sum(x['s'] for x in ev['requests']),tool=sum(x['s'] for x in ev['calls']),
               wall=ev['wall_s'],steps=row['steps'],sim=ev['sim_s'],official=int(row['official']))
        stats.update(r)
        loc=[]
        for c in ev['calls']:
            if c['tool']=='execute_grasp_attempt':break
            if c['tool']!='locate_object' or 'center_xy_m' not in c['result']:continue
            z=c['result']
            m=read(p/(z['id']+'.json'))
            dist={k:round(float(np.linalg.norm(np.array(ob['start'][:2])-z['center_xy_m'])*1000),1) for k,ob in row['objects'].items()}
            loc.append(dict(i=c['i'],query=m['query'],source=m['source']['camera'],nearest=min(dist,key=dist.get),distance_mm=dist))
        k=row['key']
        print(k,[(x['query'],x['nearest']) for x in loc],r['requests'],row['termination'],str(row['final'])[:48])
        data.append(dict(key=k,run=row['run'],pre_loc=loc,metrics=r,events=[(x['tool'],x['result'].get('reason')) for x in ev['calls']]))
    (R/(group+'.stats.json')).write_text(json.dumps(dict(totals=stats,episodes=data),indent=2))
    print(dict(stats))
if __name__=='__main__':
    for g in sys.argv[1:]:main(g)
