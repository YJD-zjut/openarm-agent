"""No inference. Inspect actual role, event identity and final tool boundary."""
from pathlib import Path
from hashlib import sha256
import json,sys
from rua_r05.signal_history import check,one
root=Path(sys.argv[1])
events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).open()))
follow=one(e for e in events if e['kind']=='research_followup')
pre=[e for e in events if e['kind']=='preflight']
label='Current user task event '
suffix=0
plain=[]
extra=0
for p in pre:
    n=p['turn']
    raw=(root/f'{n}.wire').read_bytes()
    check(sha256(raw).hexdigest()==p['wire'],'wire')
    w=json.loads(raw)
    if n<=follow['after_turn']:continue
    last=w['messages'][-1]
    check(last['role']=='user' and last['content'].startswith(label) and
        json.loads(last['content'][len(label):])==dict(event_id=follow['id'],task=follow['task']),'suffix')
    suffix+=1
    if any(m['role']=='user' and m['content']==follow['task'] for m in w['messages'][:-1]):plain.append(n)
    if n>63:extra+=json.loads((root/f'{n}.response').read_bytes())['usage']['total_tokens']
resp=(root/f'{n}.response').read_bytes()
c=one(json.loads(resp)['choices'])
m=c['message']
check(not m.get('tool_calls') and c['finish_reason']=='stop','terminal framing')
tail=events[events.index(pre[-1])+1:]
check([e['kind'] for e in tail]==['delivery','charge','answer','end'] and tail[-2]['text']==m['content'],'no new execution')
check(tail[-1]['locked']==tail[-1]['unknown']==False,'closure')
print(json.dumps(dict(followup=follow,suffix_turns=suffix,also_plain=plain,
    last_turn=n,finish=c['finish_reason'],final_native_tool_calls=m.get('tool_calls'),text=m['content'],
    final_response_sha=sha256(resp).hexdigest(),events_after_last_preflight=[e['kind'] for e in tail],
    tokens_after_turn63=extra,first_preflight_to_end_s=(tail[-1]['wall_ns']-pre[0]['wall_ns'])/1e9,
    scope='A textual tool marker is not a native request. No interpretation as voluntary task completion. Repeated suffix is an exposure, not proof of causality.'),indent=2))
