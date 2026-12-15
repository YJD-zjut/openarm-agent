"""Runs offline after audit. Does not produce commands."""
from pathlib import Path
import json,math,hashlib
def read(p):return json.loads(p.read_text())
def score(f):
    a=json.loads(f.read_text().split('MROW ')[1])
    p=Path('simulation/runs')/a['run']
    fork=read(Path('simulation/runs')/(a['mode']+'18f')/a['key']/'fork.json')
    events=read(p/'events.json')
    req=events['requests'][fork['turn']+1:]
    assert all(q['usage'] for q in req)
    seq=a['track']
    def last(g):
        rows=seq[g['steps']-14:g['steps']-9]
        assert len(rows)==5 and rows[-1]['step']==g['steps']
        return rows
    def lifted(g):
        rows=last(g)
        common=set.intersection(*[set(x['gripped']) for x in rows])
        return sorted(n for n in rows[0]['rise'] if n+'_main' in common and all(x['rise'][n]>50 for x in rows))
    target='chocolate_pudding_1'
    actions=a['actions']
    lifts=[lifted(g) for g in actions if g['tool']=='execute_grasp_attempt']
    wrong=any(n!=target for group in lifts for n in group)
    strict=bool(actions[-1].get('placed') and not wrong)
    boxes=[]
    for c in events['calls']:
        if c['i']>fork['turn'] and c['tool']=='locate_object':
            calls=read(p/f"{c['i']}.response.json")['choices'][0]['message']['tool_calls']
            arg=json.loads(next(t for t in calls if t['id']==c['id'])['function']['arguments'])
            boxes.append([c['i'],arg['camera'],arg['query'],arg['box'],len(c['result'].get('preview',{}).get('options',[]))])
    suffix=False
    if a['key']=='P8' and len(actions)>=4 and actions[-1]['tool']=='place_on_support' and actions[-2]['tool']=='execute_grasp_attempt':
        x,g=actions[-1],actions[-2]
        fin=last(x)
        after=next(c['result']['after'] for c in events['calls'] if c['i']==x['turn'] and 'after' in c['result'])
        suffix=(g['completed'] and lifted(g)==[target] and all(r['jaw'] and 'floor' not in r['other'] for r in last(g))
                and x['completed'] and x['open_index'] is not None and after['opening_m']>.07
                and x['clear_mm']>80 and x['drift']<3 and all(z['basket'] and z['official'] and not z['jaw'] for z in fin))
    hist=read(p/'history.json')
    answer=hist[-1]['content'] if hist[-1]['role']=='assistant' else None
    def total(key):return sum(q['usage'][key] for q in req)
    return dict(case=f.stem,run=p.name,requests=len(req),tokens=total('total_tokens'),input=total('prompt_tokens'),output=total('completion_tokens'),
                request_s=round(sum(q['s'] for q in req),3),wall_s=round(events['wall_s'],3),steps=a['steps'],new_steps=a['steps']-fork['step'],
                new_tools=sum(c['i']>fork['turn'] for c in events['calls']),lifts=lifts,official=a['official'],strict=strict,
                recovery=suffix if a['key']=='P8' else None,decision=answer,termination=events['termination'],boxes=boxes,
                basket_xy_mm=round(1000*max(math.dist(seq[0]['xyz'][3:5],x['xyz'][3:5]) for x in seq),3),
                actions=actions,trace=a['trace_sha'])
for f in sorted(Path('.').glob('F?P?.audit')):
    print(json.dumps(score(f),ensure_ascii=False))
