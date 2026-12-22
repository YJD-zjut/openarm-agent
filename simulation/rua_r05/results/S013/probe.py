"""Real frozen S013 inputs through preflight 98. No evaluation exposed online."""
from hashlib import sha256
from pathlib import Path
import sys,json
from collections import defaultdict
import numpy as np
from rua_r05.signal_history import one,check
from rua_r05.sheet_delivery import capture_images
from r01_a11_score import SIDE

root=Path(sys.argv[1])
hashes={}
def prefix(file,until):
    rows=[]
    digest=sha256()
    with file.open('rb') as stream:
        for raw in stream:
            digest.update(raw)
            e=json.loads(raw)
            rows.append(e)
            if until(e):
                hashes[str(file.relative_to(root))]=digest.hexdigest()
                return rows
    raise ValueError('boundary missing')
es=prefix(one(root.glob('?'*32+'.jsonl')),lambda e:e['kind']=='preflight' and e['turn']==98)
pre={e['turn']:e for e in es if e['kind']=='preflight'}
def wire(i):
    data=(root/f'{i}.wire').read_bytes()
    check(sha256(data).hexdigest()==pre[i]['wire'],'wire hash')
    hashes[f'{i}.wire']=pre[i]['wire']
    return json.loads(data)
samples=defaultdict(list)
for j,e in enumerate(es):
    if e['kind']!='sample' or e['state']['steps']<208:continue
    step=e['state']['steps']
    turn=next(t['turn'] for t in es[j+1:] if t['kind']=='preflight')
    status=capture_images(root,e,wire(turn))
    check(status['verified'],'missing wire image')
    with np.load(root/status['source_packet'],allow_pickle=False) as x:
        for k,h in e['hashes'].items():
            check(sha256(x[k].tobytes()).hexdigest()==h,'source hash')
    samples[step].append(dict(snapshot=e['snapshot_id'],wire=turn,sim_s=e['state']['time'],
                              rgbd_and_calibration=sha256(json.dumps(e['hashes'],sort_keys=True).encode()).hexdigest()))
probes=[]
for turn in (95,96):
    response=(root/f'{turn}.response').read_bytes()
    hashes[f'{turn}.response']=sha256(response).hexdigest()
    call=one(json.loads(response)['choices'][0]['message']['tool_calls'])
    check(call['function']['name']=='workspace','tool')
    parent=call['id']
    request=json.loads(call['function']['arguments'])
    result=json.loads(one(m for m in wire(turn+1)['messages'] if m.get('tool_call_id')==parent)['content'])
    check(result==one(e for e in es if e['kind']=='receipt' and e['call_id']==parent)['result'],'receipt')
    check(result['status']=='read' and not result['dispatched_executions'],'unexpected motion')
    points=[]
    output=result['output']['result']
    values=output if isinstance(output,list) else output['wrist']+output['agent']
    for c,out in zip(result['components'],values,strict=True):
        cid=c['call_id']
        record=one(e for e in es if e['kind']=='g2_result' and e['cid']==cid)
        check(record['parent']==parent and record['status']=='read' and c['tool']=='surface_point','component')
        dec=one(e for e in es if e['kind']=='decision' and e['intent']['call_id']==cid)
        metric=one(e for e in es if e['kind']=='metric' and e['decision']==dec['id'])
        m=metric['result']
        q=m['query']
        check(dec['source']=='self' and dec['intent']['args']==q and q['snapshot_id']==samples[224][-1]['snapshot'],'source')
        check(out==dict(px=[q['x'],q['y']],world=m['world_m'],span=m['depth_span_m'],valid=m['valid_3x3']),'output')
        points.append(dict(metric=metric['id'],camera=q['camera'],**out))
    probes.append(dict(turn=turn,request=request,points=points))
moves=[]
for turn in (63,79,84,97):
    segment=es[es.index(pre[turn]):es.index(pre[turn+1])]
    v=one(e['result'] for e in segment if e['kind']=='receipt' and 'execution' in e['result'])
    native=(root/f'{turn}.response').read_bytes()
    hashes[f'{turn}.response']=sha256(native).hexdigest()
    call=one(json.loads(native)['choices'][0]['message']['tool_calls'])
    check(call['function']['name']=='move','native request')
    check(call['id']==one(e['call_id'] for e in segment if e['kind']=='receipt' and 'execution' in e['result']),'native id')
    check(json.loads(call['function']['arguments'])==v['physical_feedback']['request']['args'],'native args')
    check(any(m.get('tool_call_id')==call['id'] and json.loads(m['content']).get('execution')==v['execution']
              for m in wire(turn+1)['messages'] if m['role']=='tool'),'next input')
    b=v['body']
    t=v['physical_feedback']['accepted']
    check(v['status']=='motion_completed' and t['frame']=='world_delta','verified command')
    moves.append(dict(turn=turn,end=b['steps'],sim_s=b['time'],execution=v['execution'],
                      requested_m=t['delta_world_m'],tcp_dz_mm=1000*(b['eef'][2]-t['origin_world_m'][2])))
rows=prefix(root/'evaluation/a11.jsonl',lambda r:r['terminal'] and r['time']==moves[-1]['sim_s'])
for move in moves:
    x=one(r for r in rows if r['terminal'] and r['time']==move['sim_s'])
    check(x['key'][0]==move['execution'],'physical binding')
    move.update(clearance_mm=x['objects']['21']['clearance']*1000)
after=[r for r in rows if r['time']>=moves[0]['sim_s']]
def opposed(r):
    return {SIDE[a] for a,b,ok in r['fingers'] if b==21 and ok}=={0,1} and not r['objects']['21']['links']
print(json.dumps(dict(probes=probes,moves=moves,samples=samples,hashes=hashes,
    extra_min_blue_clearance_mm=min(r['objects']['21']['clearance'] for r in after)*1000,
    extra_samples_without_free_opposition=sum(not opposed(r) for r in after),
    scope='Prefix only through preflight 98. No claim that all pixels belong to the intended object or the model acted on them.'),indent=2))
