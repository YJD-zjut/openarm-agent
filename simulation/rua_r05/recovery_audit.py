"""Offline chain for a completed first transfer before a different second task."""
from hashlib import sha256
import json
from pathlib import Path
from r04b_tasks_score import motion
from rua_r05.task_evidence import window


def audit(root):
    files={}
    def read(name):
        data=(root/name).read_bytes()
        files[name]=sha256(data).hexdigest()
        return json.loads(data)
    # Use only complete rows. The episode may still be receiving later events.
    def rows(path):
        data=path.read_bytes()
        return list(map(json.loads,data[:data.rfind(b'\n')+1].splitlines()))
    log,=[events for f in root.glob('*.jsonl') if len(f.stem)==32
          and (events:=rows(f)) and events[0]['kind']=='start']
    k=next(i for i,r in enumerate(log) if r['kind']=='research_followup')
    follow=log[k]
    receipts={r['call_id']:r['result'] for r in log[:k] if r['kind']=='receipt'}
    boundary=next(v['body'] for v in reversed(list(receipts.values()))
                  if v.get('body',{}).get('id')==follow['state_id'])
    physical=window(rows(root/'evaluation/a11.jsonl'),0,boundary['time'])
    closes=[]
    tokens=0
    for n in range(1,follow['after_turn']+1):
        reply=read(f'{n}.response')
        tokens+=reply['usage']['total_tokens']
        msg=reply['choices'][0]['message']
        for call in msg.get('tool_calls') or []:
            fn=call['function']
            if fn['name']!='gripper' or json.loads(fn['arguments']).get('command')!='close':
                continue
            receipt=receipts[call['id']]
            next_wire=read(f'{n+1}.wire')
            delivered=[json.loads(m['content']) for m in next_wire['messages']
                       if m.get('tool_call_id')==call['id'] and m['role']=='tool']
            body=receipt['body']
            at=window(physical,body['time'],body['time'])
            closes.append(dict(turn=n,call=call['id'],execution=receipt['execution'],
                equal_next_wire=delivered==[receipt],status=receipt['status'],step=body['steps'],
                eef=body['eef'],gap=body['gap_m'],checks=body['contact_checks'],
                physical_fingers=[r['fingers'] for r in at]))
    return dict(run=root.name,after_turn=follow['after_turn'],state=follow['state_id'],
                boundary_time_s=boundary['time'],steps=boundary['steps'],root_tokens=tokens,
                closes=closes,first_goal_body19=motion(physical),answer=msg.get('content'),
                files=files,scope='First transfer window only. Receipt delivery does not establish causal use. No automatic training label.')

if __name__=='__main__':
    import sys
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
