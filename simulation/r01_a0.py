"""R01 A0 limited camera choices. No evaluation labels in the actor."""
import json
import time
import hashlib
import http.client
from pathlib import Path
from r01_first import First, Session, view
from r01_short import tool
from harness01.context import invoke

ROOT=Path('../../R01/a0')
START=Path('../../R01/first')
GROUPS=('review','fixed','choice')
TASK='Read the two large English words printed on the small blue and white rectangular box. If unreadable answer UNKNOWN. Use only the images.'
FORMAT='Report only the words or UNKNOWN. For a reading add | camera name | approximate center x,y in 384x384 pixels from top left.'
TOOLS=[tool('observe','Read both cameras at the present pose, without advancing physics.',{},[]),
       tool('move_view','One empty-arm move from start. A shifts toward image left and slightly forward, B toward the foreground and slightly left in the initial agentview. Wrist orientation changes. No new images until observe.',{'view':dict(type='string',enum=['A','B'])},['view'])]


def request(messages,tools):
    data=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=4096,messages=messages)
    if tools:
        data['tools']=tools
    return data


def ask(session,messages,tools,turn,deadline):
    def send(wire):
        remaining=deadline-time.monotonic()
        if remaining<=0:
            raise TimeoutError
        conn=http.client.HTTPConnection('127.0.0.1',11439,timeout=min(75,remaining))
        try:
            conn.request('POST','/v1/chat/completions',json.dumps(wire),{'Content-Type':'application/json'})
            raw=conn.getresponse().read()
            (session.arm.run/f'{turn}.response').write_bytes(raw)
            answer=json.loads(raw)
            session.delivery(wire,answer)
            return answer
        finally:
            conn.close()
    answer=invoke(request(messages,tools),session.arm.run,send)
    choice=answer['choices'][0]
    if choice['finish_reason']=='length' or time.monotonic()>deadline:
        raise RuntimeError('budget')
    messages.append(choice['message'])
    return choice['message']


def execute(session,name,args,cid):
    if name=='observe' and args=={}:
        return session.call(cid,name,args,session.current()['id'])
    if name!='move_view' or args not in ({'view':'A'},{'view':'B'}) or session.log.op:
        raise ValueError('outside registered views')
    intent=json.loads((ROOT/'views.json').read_text())[args['view']]
    return session.call(cid,'move',intent,session.current()['id'])


def trial(session,group,deadline):
    initial=view(session)
    messages=[dict(role='system',content=FORMAT),dict(role='user',content=TASK),initial]
    first=ask(session,messages,[],1,deadline)
    if first.get('tool_calls'):
        raise ValueError('unexpected tool')
    session.source='deterministic' if group=='fixed' else 'self'
    if group=='fixed':
        result=execute(session,'move_view',{'view':'B'},'fixed_move')
        if result['status']!='motion_completed':
            raise RuntimeError(result)
        obs=execute(session,'observe',{},'fixed_read')
        if obs['status']!='read':
            raise RuntimeError(obs)
        messages.append(view(session))
    elif group=='review':
        messages.append(initial)
    messages.append(dict(role='user',content=TASK+' You may answer now or use available tools. '+FORMAT))
    for turn in range(2,6):
        available=TOOLS if group=='choice' else TOOLS[:1]
        msg=ask(session,messages,available if turn<5 else [],turn,deadline)
        calls=msg.get('tool_calls') or []
        if not calls:
            return
        if len(calls)!=1 or turn==5:
            raise ValueError('invalid turn')
        call=calls[0]
        fn=call['function']
        if fn['name'] not in [t['function']['name'] for t in available]:
            raise ValueError('unavailable')
        if time.monotonic()>=deadline:
            raise TimeoutError
        if not isinstance(call.get('id'),str) or not call['id'] or call['id'] in session.seen:
            raise ValueError('invalid call id')
        session.source='self'
        result=execute(session,fn['name'],json.loads(fn['arguments']),call['id'])
        messages.append(dict(role='tool',tool_call_id=call['id'],content=json.dumps(result)))
        if result['status']=='read':
            messages.append(view(session))
        elif result['status']!='motion_completed':
            raise RuntimeError(result)


def main(group):
    if group not in GROUPS:
        raise ValueError(group)
    for path,expected in json.loads((START/'inputs.json').read_text()).items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=expected:
            raise RuntimeError(path)
    (ROOT.parent/('a0-attempt-'+group)).touch(exist_ok=False)
    deadline=time.monotonic()+480
    arm=First(dict(fixture14=3302,initial=0))
    try:
        session=Session(arm,'qwen4','self',64)
        try:
            if any(arm.data[k].tolist()!=v for k,v in json.loads((START/'start.json').read_text()).items()):
                raise RuntimeError('start mismatch')
            session.event('condition',group=group)
            trial(session,group,deadline)
        finally:
            session.close()
    finally:
        arm.close()


if __name__=='__main__':
    import sys
    main(sys.argv[1])
