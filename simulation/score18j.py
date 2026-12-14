"""Audit all runs, do not promote claims or matched replays to policy labels."""
from pathlib import Path
from collections import defaultdict,Counter
import hashlib,json
def rows(f):return list(map(json.loads,Path(f).read_text().splitlines()))
def read(f):return json.loads(f.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
audit=rows('audit.jsonl')
orig=rows('old.jsonl')
motion={x['run']:x for x in orig+rows('motion.jsonl')}
r=Path('../g18/simulation/runs')
pool=[];metrics=defaultdict(Counter);starts={}
for a in audit:
    p=r/a['run'];g=a['group'][:2];k=a['key']
    t=motion.get(a['run'],{}).get('trace',[])
    h=p/'evaluation/trace.jsonl'
    start=[x['state'] for x in rows(h)[:10]]
    assert starts.setdefault(k,start)==start
    if g=='JA':
        assert a['prefix_max']==0
        src=rows(r/a['q']['run']/'evaluation/trace.jsonl')
        assert all(x['u']==y['u'] for x,y in zip(rows(h)[:a['q']['step']],src))
    else:
        assert a['attempts']<=14 and a['forced']==0
        metrics[g].update({q:a[q] for q in ['official','requests','tokens','calls','steps','reasoning','wall_s','model_s','tool_s']})
    assert a['steps']<=230
    print(k,g,a['official'],a['steps'],a['termination'],a.get('tokens'),[v['raised'] for v in a['motion']], [v['reason'] for v in a['motion']],max((z[1] for z in t),default=None),str(a['final'])[-60:])
    correct=False
    for m in a['motion']:
        if m['name']=='execute_grasp_attempt':
            correct=m['raised']==[('orange_juice_1' if k.startswith('J') else 'chocolate_pudding_1')] and m['status']=='motion_completed'
            tag='target_lift' if correct else 'other_or_unresolved'
        else:
            tag='placed' if correct and a['official'] and m==a['motion'][-1] and m['status']=='motion_completed' else 'unverified_place'
        d=dict(run=p.name,layout=k,group=g,step=m['step'],tag=tag,trace=sha(h),source='forced' if g=='JA' else 'local_model',train=False)
        if g!='JA':
            j=m['request'];d.update(turn=j+1,request=sha(p/f'{j}.request.json'),response=sha(p/f'{j}.response.json'))
        pool.append(d)
for g,v in metrics.items():print(g,dict(v))
Path('screen.jsonl').write_text(''.join(json.dumps(d)+'\n' for d in pool))
D=Path('decisions')
if D.exists():
 for f in sorted(D.glob('*.track.json')):
    name=f.name.split('.')[0];x=motion[name];assert x['key'] in ('J','J3','J4','J5')
    a,b=[read(D/(name+'_'+m+'.request.json')) for m in ['raw','delta']]
    assert a['messages'][0]['content'][:-1]==b['messages'][0]['content'][:-1]
    print(x['key'],x['group'],x['trace'][-1][3],read(f)['estimate']['xy_mm'],end=' ')
    for m in ['raw','delta']:
        v=read(D/(name+'_'+m+'.response.json'))
        print(repr(v['response']['choices'][0]['message']['content'].strip()[:25]),v['response']['usage']['total_tokens'],end=' ')
    print()
