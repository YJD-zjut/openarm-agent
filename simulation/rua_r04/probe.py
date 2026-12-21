"""Offline school 4B lifecycle probes. No tool execution."""
import json,time,os
from pathlib import Path
from rua_g2.service import Native,PROFILE
from rua_g2.episode import General
home=Path(os.environ['R04_OUTPUT'])
for n in (1,15872,16640):
    client=Native(16384)
    wire=dict(profile=PROFILE,model='qwen4',temperature=0,reasoning_effort='low',
              messages=[dict(role='user',content=' x'*n+'\n请仅回复 OK。')],tools=[])
    (home/f'{n}.wire').write_text(json.dumps(wire))
    t=time.monotonic()
    r=client(wire)
    (home/f'{n}.response').write_text(json.dumps(r))
    print(n,round(time.monotonic()-t,3),{k:r.get(k) for k in ('delivery','error','usage','prompt_tokens','stop','peak_bytes','bridge_request_id')})
    if r.get('delivery')!='reply_received' or r.get('error') not in ('context_limit',None):raise RuntimeError('see response')
