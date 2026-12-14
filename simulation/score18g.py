"""Run after audit18f.py V18f. Source trajectories live under F and G roots."""
from pathlib import Path
from collections import Counter
import json,sys,hashlib

def read(p):
    return json.loads(p.read_text())

def lines(p):
    return [json.loads(x) for x in p.read_text().splitlines()]

def cost(p):
    z=read(p)
    return z['response']['usage']['total_tokens'], z['elapsed']

def sig(p):
    ev=read(p/'events.json')
    ids={}
    rows=[]
    ix=None
    for c in ev['calls']:
        r=c['result']
        if c['tool']=='locate_object' and 'id' in r:
            ids[r['id']]=r
        if c['tool']=='prepare_grasp_preview' and r.get('options'):
            ix=c['i'];break
    if ix is None:return None
    for m in read(p/'history.json'):
        for tc in m.get('tool_calls',[]):
            q=tc['function']
            a=json.loads(q['arguments'])
            if tc['id']==c['id']:
                oid=a['object_id']
                obj=read(p/(oid+'.json'))
                cam=obj['source']['revision']
                return dict(actions=rows,query=obj['query'],view=obj['source']['camera'],turn=ix+1,
                            mask=hashlib.sha256((p/(oid+'.png')).read_bytes()).hexdigest(),
                            rgb=hashlib.sha256((p/(cam+'.png')).read_bytes()).hexdigest(),
                            next_tool=next((x['tool'] for x in ev['calls'] if x['i']>ix),None))
            rows.append([q['name'],a.get('camera'),a.get('query'),a.get('box')])
    raise RuntimeError(p)

def main(oldroot,oldaudit,newaudit,out):
    old={x['key']:x for x in lines(oldaudit) if x['group']=='Q18f'}
    records=lines(newaudit)
    assert len(records)==6 and set(old)=={x['key'] for x in records}
    result=[]
    for r in records:
        k=r['key'];p=Path('runs')/r['run'];q=oldroot/old[k]['run']
        before=sig(q);after=sig(p)
        t=p/'identity.response.json'
        tokens,seconds=cost(t) if t.exists() else (0,0)
        events=read(p/'events.json')
        review=[c['result']['independent_visual_estimate']['answer'] for c in events['calls'] if 'independent_visual_estimate' in c['result']]
        assert len(review)==int(t.exists())==int(bool(after))
        raised=[n for m in r['motion'] if m['name']=='execute_grasp_attempt' for n in m['raised']]
        target={'P':'chocolate_pudding_1','C':'cream_cheese_1','J':'orange_juice_1'}[k[0]]
        same=bool(before and after and all(before[f]==after[f] for f in ['query','view','rgb','mask','actions','turn']))
        z=dict(key=k,run=r['run'],before=before,after=after,same_preview_inputs=same,review=review,
               outcome=r['official'],target_up=target in raised,raised=raised,termination=r['termination'],
               calls=r['calls'],steps=r['steps'],model_requests=r['attempts']+len(review),total_tokens=r['tokens']+tokens,
               reviewer_tokens=tokens,reviewer_s=seconds,model_s=r['model_s']+seconds,wall_s=r['wall_s'],
               approved=False,claim_raw=r['final'])
        print(k,review,same,raised,r['official'],r['termination'],str(r['final'])[:75])
        result.append(z)
    out.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in result))
    for g,data in [('F',old.values()),('G',result)]:
        print(g,{k:round(sum(x[k] for x in data),2) for k in ['steps','calls','model_s','wall_s']+(['tokens','attempts'] if g=='F' else ['total_tokens','model_requests','reviewer_tokens','reviewer_s'])})

if __name__=='__main__':main(*map(Path,sys.argv[1:]))
