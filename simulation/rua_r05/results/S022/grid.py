"""Offline S022-specific verification. Do not execute model-authored code."""
import ast,json,sys
from pathlib import Path
from hashlib import sha256
from rua_r05.signal_history import check,one


def audit(root):
    events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    def turn(n):
        e=one(e for e in events if e['kind']=='preflight' and e['turn']==n)
        raw=(root/f'{n}.wire').read_bytes()
        check(sha256(raw).hexdigest()==e['wire'],'wire')
        return json.loads(raw)
    def calls(n):
        return json.loads((root/f'{n}.response').read_bytes())['choices'][0]['message']['tool_calls']
    call=one(calls(6))
    check(call['function']['name']=='workspace','program')
    args=json.loads(call['function']['arguments'])
    tree=ast.parse(args['code'])
    loops=[n for n in ast.walk(tree) if isinstance(n,ast.For)]
    check([ast.unparse(n.iter) for n in loops]==['range(195, 250, 5)','range(198, 242, 4)'],'grid')
    check(ast.unparse(one(n for n in ast.walk(tree) if isinstance(n,ast.If)).test)=='w and w[2] > 0.03','selection')
    parent=one(e for e in events if e['kind']=='g2_intent' and e['cid']==call['id'])
    check(parent['parent'] is None and parent['args']==args,'intent')
    reads=[e for e in events if e['kind']=='g2_intent' and e['parent']==call['id']]
    returned=one(e['result'] for e in events if e['kind']=='receipt' and e['call_id']==call['id'])
    check(returned['dispatched_executions']==[] and returned['status']=='read','program execution')
    check([c['call_id'] for c in returned['components']]==[e['cid'] for e in reads],'children')
    links={e['intent']['call_id']:e['id'] for e in events if e['kind']=='decision'}
    metrics={e['decision']:e['result'] for e in events if e['kind']=='metric'}
    grid=[[x,y] for x in range(195,250,5) for y in range(198,242,4)]
    points=[];snaps=set()
    for e,xy in zip(reads,grid,strict=True):
        query=e['args'];v=metrics[links[e['cid']]]
        check(e['tool']=='surface_point' and v['status']=='read' and v['query']==query and
              query['camera']=='agentview' and [query['x'],query['y']]==xy,'metric')
        snaps.add((query['snapshot_id'],v['state_id'],v['measured_sim_s']))
        if v['world_m'][2]>.03:points.append(xy+[round(z,4) for z in v['world_m']])
    check(returned['output']['result']==dict(n=len(points),pts=points),'selected points')
    w=turn(7)
    msg=one(m for m in w['messages'] if m.get('tool_call_id')==call['id'])
    check(json.loads(msg['content'])==returned,'receipt delivery')
    original=one(m for m in w['messages'] if m['role']=='assistant' and call in (m.get('tool_calls') or []))
    exposed=[]
    for n in range(1,8):
        w=turn(n)
        f=one(t['function'] for t in w['tools'] if t['function']['name']=='move')
        if 'world_delta' in f['parameters']['properties']['frame']['enum']:
            exposed.extend([dict(turn=n,cid=m['tool_call_id']) for m in w['messages'] if m['role']=='tool'
                and 'world vector m; no direct move mode' in m['content']])
    return dict(program=args,source=one(snaps),grid_size=len(grid),selected=len(points),
        before=calls(5),after=calls(7),contradictions_first_seven=exposed,
        scope='Exposure and ordering, not causal use, semantic identity or grasp success.')
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
