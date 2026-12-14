"""Offline only. Unapproved decisions, exact source references, separate physics."""
from pathlib import Path
from collections import Counter
import json,sys,hashlib
def get(p):return json.loads(p.read_text())
def images(d):
    return [hashlib.sha256(c['image_url']['url'].encode()).hexdigest()
            for m in d['messages'] if isinstance(m.get('content'),list)
            for c in m['content'] if c['type']=='image_url']
def index(path):
    exposure={}
    for l in Path(path).read_text().splitlines():
        r=json.loads(l)
        p=Path('runs')/r['run']
        if not (p/'events.json').exists():continue
        e=get(p/'events.json')
        for j,t in enumerate(e['requests']):
            if j<r['forced']:continue
            cloud=(p/f'{j}.sent.json').exists()
            inp=p/(f'{j}.sent.json' if cloud else f'{j}.request.json')
            out=p/f'{j}.response.json'
            d=get(inp);a=get(out)
            calls=[c for c in e['calls'] if c['i']==j]
            image_ids=images(d)
            if j==4 and r['group'] in ('Q18e','H18e'):
                key=r['key']
                if r['group']=='Q18e':exposure[key]=image_ids
                else:assert exposure[key]==image_ids and r['prefix_max']==0
            example=dict(family='D7_cycle',group=r['group'],layout=r['key'],run=p.name,turn=j,
               input=str(inp),output=str(out),images=image_ids,model=a.get('model'),
               tools=[c['tool'] for c in calls],call_ids=[c['id'] for c in calls],
               attempts_before=sum(c['i']<j and 'after' in c['result'] for c in e['calls']),
               evidence=[m for m in r['motion'] if m['request']==j],
               final_label_offline_only=r['official'],review='api_failure' if 'error' in a else 'pending',approved=False)
            print(json.dumps(example))
if __name__=='__main__':index(sys.argv[1])
