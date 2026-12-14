"""Offline only. No evaluator data in proposed model inputs."""
import json,sys,hashlib
from pathlib import Path
from collections import defaultdict
def read(p):return json.loads(p.read_text())
def fingerprint(p):return hashlib.sha256(p.read_bytes()).hexdigest()
root=Path(sys.argv[1])
agg=defaultdict(list)
with (root/'candidates.jsonl').open('w') as out:
 for a in map(json.loads,(root/'audit.jsonl').read_text().splitlines()):
    k=a['key']
    if k not in ('J2','P2','J','C2'):continue
    p=Path('runs')/a['run'];ev=read(p/'events.json')
    c=next(x for x in ev['calls'] if 'independent_visual_estimate' in x['result'])
    r=c['result'];i=c['i']+1
    assert a.get('prefix_max',0)==0 and a['forced'] in (0,i)
    assert r['independent_visual_estimate']['answer']=='no'
    aux=r.get('alternative_from_other_camera',{})
    alt=aux.get('preview',{}).get('options',[])
    ids=lambda os:{z['preview_id'] for z in os}
    choice='none';j=None
    for m in range(i,a['attempts']):
        for tc in read(p/f'{m}.response.json')['choices'][0]['message'].get('tool_calls',[]):
            if tc['function']['name']=='execute_grasp_attempt' and j is None:
                j=m;pid=json.loads(tc['function']['arguments'])['preview_id']
                choice='original' if pid in ids(r['options']) else 'alternate' if pid in ids(alt) else 'other'
    target={'C':'cream_cheese_1','P':'chocolate_pudding_1','J':'orange_juice_1'}[k[0]]
    raised=[n for v in a['motion'] if v['name']=='execute_grasp_attempt' for n in v['raised']]
    g=a['group']
    extra=[read(z) for z in [p/'crop.response.json',p/'alt.response.json'] if z.exists()]
    suffix=ev['requests'][i:]
    t=sum((x['usage'] or {}).get('total_tokens',0) for x in suffix)+sum(x['response']['usage']['total_tokens'] for x in extra)
    sec=sum(x['s'] for x in suffix)+sum(x['elapsed'] for x in extra)
    row=dict(case=k,group=g,run=p.name,split='diagnostic_only',train=False,first_live=i,
        label_source='offline physics',task_success=a['official'],raised=raised,target_lift=target in raised,
        chosen=choice,action_index=j,termination=a['termination'],steps=a['steps'],post_requests=len(suffix)+len(extra),
        post_tokens=t,post_model_s=sec,alternative_count=len(alt),crop=r['independent_visual_estimate'].get('crop_answer'),
        evidence_sha256=fingerprint(p/'evaluation/trace.jsonl'),decision_sha256=fingerprint(p/f'{j}.request.json') if j is not None else None)
    print(json.dumps(row),file=out)
    agg[g].append(row)
    print(g,k,choice,raised,a['official'],len(alt),row['crop'],a['termination'],[v['reason'] for v in a['motion']],str(a['final'])[-42:])
for g,rows in agg.items():
 print(g,len(rows),*[round(sum(x[q] for x in rows),2) for q in ('task_success','target_lift','post_requests','post_tokens','post_model_s','steps')])
