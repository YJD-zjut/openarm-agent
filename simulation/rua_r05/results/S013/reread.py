"""Verify later native requests for the two program results, not their causal use."""
import sys,json
from pathlib import Path
from hashlib import sha256
from rua_r05.signal_history import check,one

root=Path(sys.argv[1])
events=[]
with one(root.glob('?'*32+'.jsonl')).open() as f:
    for line in f:
        e=json.loads(line)
        events.append(e)
        if e['kind']=='preflight' and e['turn']==158:break
pre={e['turn']:e for e in events if e['kind']=='preflight'}
hashes={}
def load(n,ext='wire'):
    filename=f'{n}.{ext}'
    raw=(root/filename).read_bytes()
    hashes[filename]=sha256(raw).hexdigest()
    if ext=='wire':check(hashes[filename]==pre[n]['wire'],'wire')
    return json.loads(raw)

saved={}
reads=[]
turns=(113,115,117,124,132,136,145,150,152,157)
for turn in (95,96,*turns):
    w=load(turn)
    view=json.loads(one(m['content'][0]['text'] for m in w['messages'] if isinstance(m['content'],list)))
    b=view['body']
    message=one(load(turn,'response')['choices'])['message']
    after=load(turn+1)['messages']
    for c in message['tool_calls']:
        cid=c['id']
        fn=c['function']['name']
        if fn not in ('workspace','read_asset'):continue
        args=json.loads(c['function']['arguments'])
        key=args['key']
        check(any(c in (m.get('tool_calls') or []) for m in after if m['role']=='assistant'),'native tool')
        v=json.loads(one(m['content'] for m in after if m.get('tool_call_id')==cid))
        check(v['status']=='read','status')
        if fn=='workspace':
            check(v['body']['id']==b['id'] and not v['dispatched_executions'],'program')
            saved[key]=(v['output']['result'],dict(turn=turn,call=cid,step=b['steps'],state=b['id'],
                         snapshot=view['snapshot']['snapshot_id'],sim_s=b['time']))
            continue
        req=one(e for e in events if e['kind']=='asset_request' and e['call_id']==cid)
        result=one(e for e in events if e['kind']=='asset_result' and e['call_id']==cid)
        check(req['source']=='self' and req['args']==args and req['tool']==fn and result['result']==v,'source')
        item=v['asset']['workspace']
        value,origin=saved[key]
        check(item['key']==key and item['value']==value and item['verification']=='unverified','returned value')
        reads.append(dict(turn=turn,key=key,call=cid,origin=origin,current_step=b['steps'],age_s=b['time']-origin['sim_s'],
                    source_fields=list(item),value_hash=sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()))
check(len(reads)==20 and all({r['key'] for r in reads if r['turn']==n}==set(saved) for n in turns),'coverage')
print(json.dumps(dict(reads=reads,hashes=hashes,scope='Historical value retrieval only. No cross-task transfer or decision benefit inferred.'),indent=2))
