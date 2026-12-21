"""R01 A0-V2 S2/S3. Requires a separate start decision."""
import hashlib
import http.client
import json
import sys
import time
from pathlib import Path
import numpy as np
from harness01.context import compact
from r01_short import view
from r01_first import Session
from r01_v2_witness import START, Witness, render
from r01_v2_plan import allowed, prompt, request
from r01_v2_protocol import dispatch
from r01_v2_count import count, check, usage

LIMIT={'review':10,'fixed':64,'choice':118}
def sha(b):
    return hashlib.sha256(b).hexdigest()

SCENES={'S2':('blue',True),'S3':('red',False)}

def optical(s):
    a=s.arm
    path=a.run/f'optical-{a.i-1}.npy'
    x=np.load(path)
    if not s.snapshot or x[0]!=s.current()['time'] or not np.isfinite(x).all():
        raise ValueError('observation clock or state')
    old=a.data
    try:
        a.data=dict(old,**render(x,*SCENES[s.scene]))
        parts=view(s)['content'][1:]
    finally:
        a.data=old
    s.event('optical',packet=a.i-1,snapshot=s.snapshot,state_sha=sha(path.read_bytes()),
            parts_sha=sha(json.dumps(parts).encode()))
    return parts

def send_http(raw,left,*,timeout=75):
    # An uncapped local request may wait for service completion. A finite
    # session deadline, if present, is never overridden.
    wait=left if timeout is None else min(timeout,left)
    c=http.client.HTTPConnection('127.0.0.1',11439,timeout=None if wait==float('inf') else wait)
    try:
        c.request('POST','/v1/chat/completions',raw,{'Content-Type':'application/json'})
        r=c.getresponse()
        return r.status,r.read()
    finally:
        c.close()

def remaining(deadline):
    left=deadline-time.monotonic()
    if left<=0:
        raise TimeoutError('time budget')
    return left

def trial(s,group,deadline,send=send_http):
    pose='start'
    spent=0
    initial=optical(s)
    messages=prompt(initial)
    if group=='review':
        messages.append(dict(role='user',content=initial))
    elif group=='fixed':
        s.source='deterministic'
        remaining(deadline)
        pose,result=dispatch(s,'choice',pose,'fixed_move','move_view',{'view':'B'})
        obs=s.call('fixed_sample','observe',{},s.current()['id'])
        if obs['status']!='read' or obs['body']!=result['body']:
            raise ValueError('fixed sample')
        messages.append(dict(role='user',content=optical(s)))
    s.source='self'
    for turn in range(1,9):
        remaining(deadline)
        wire=compact(request(messages,allowed(group,pose)))
        raw=json.dumps(wire).encode()
        (s.arm.run/f'{turn}.wire').write_bytes(raw)
        audit={}
        n=count(wire,audit)
        s.event('preflight',turn=turn,wire=sha(raw),spent=spent,**audit)
        check(n,spent)
        status,b=send(raw,remaining(deadline))
        (s.arm.run/f'{turn}.response').write_bytes(b)
        out=json.loads(b)
        s.delivery(wire,out)
        spent+=usage(n,out)
        s.event('charge',turn=turn,spent=spent,status=status)
        remaining(deadline)
        if status!=200 or out.get('error') or out.get('model')!='qwen4':
            raise ValueError('response')
        choice,=out['choices']
        m=choice['message']
        calls=m.get('tool_calls') or []
        if m['role']!='assistant':
            raise ValueError('role')
        if not calls:
            if choice['finish_reason']!='stop' or not isinstance(m.get('content'),str) or not m['content'].strip():
                raise ValueError('missing final')
            s.event('answer',turn=turn,text=m['content'])
            return m['content']
        if choice['finish_reason']!='tool_calls' or len(calls)!=1 or calls[0]['type']!='function':
            raise ValueError('incomplete or concurrent call')
        call=calls[0]
        cid=call['id']
        fn=call['function']
        name=fn['name']
        args=json.loads(fn['arguments'])
        pose,result=dispatch(s,group,pose,cid,name,args)
        if result['status'] not in ('read','motion_completed') or s.unknown:
            raise RuntimeError('unconfirmed')
        messages.extend([m,dict(role='tool',tool_call_id=cid,content=json.dumps(result))])
        if name=='observe':
            messages.append(dict(role='user',content=optical(s)))

    raise RuntimeError('request budget exhausted, no terminal answer')

def main(group,scene):
    if scene not in SCENES: raise ValueError('scene')
    limit=LIMIT[group]
    pins=json.loads((START/'inputs.json').read_text())
    pins[str(START.parent/'a0/views.json')]='b558e8543980686b375878c8df44de4ba07cf452bcdc0eed33ffb644dc474770'
    pins.update({str(START/k):v for k,v in {
        'compiled-input.xml':'334e6f79d992c72d63eee84248241f7f202b6ca42146c3093a6115e6ae8a73fe',
        'cameras.json':'9decefb1cb26da71cf58a725b535bdd2eb1e1ecbf0a804af3a234a371cc824dc',
        'start.json':'a55b1813bdde39d6c371bedcb8e464a5443ecab225c5b6820049878a24b0a5d2',
        'inputs.json':'47711b5a67f080c72d409604d27f01444022264f565505ace4ac21b3e3ab2165'
    }.items()})
    for path,h in pins.items():
        if sha(Path(path).read_bytes())!=h:
            raise ValueError(path)
    (START.parent/f'v2-{scene}-attempt-{group}').touch(exist_ok=False)
    deadline=time.monotonic()+600
    arm=Witness(dict(fixture14=3302,initial=0))
    try:
        s=Session(arm,'qwen4','self',limit)
        try:
            s.scene=scene
            s.event('condition',group=group,scene=scene)
            if s.current()['steps']!=10 or s.current()['locked'] or any(
                    arm.data[k].tolist()!=v for k,v in json.loads((START/'start.json').read_text()).items()):
                raise ValueError('start mismatch')
            trial(s,group,deadline)
        except Exception as exc:
            s.event('stopped',reason=repr(exc))
            raise
        finally:
            s.close()
    finally:
        arm.close()

if __name__=='__main__':
    if sys.argv[1:2]!=['--approved'] or len(sys.argv)!=4:
        raise SystemExit('requires approval, scene and group')
    main(sys.argv[3],sys.argv[2])
