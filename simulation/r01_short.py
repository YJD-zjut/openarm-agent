"""R01-07 isolated interface probes. No evaluator in actor."""
import sys,time,json,io,base64,http.client,math
from pathlib import Path
from PIL import Image
from bridge11 import Arm
from r01_session import Session,CAMS
from r01_api import resolve
from harness01.context import invoke

def tool(name,desc,props,required):
    return dict(type='function',function=dict(name=name,description=desc,parameters=dict(
        type='object',properties=props,required=required,additionalProperties=False)))
tools=[
 tool('move','Top-down. world = absolute m; current_tcp = local displacement m at dispatch; snapshot_tcp = local displacement m at cited current snapshot only. Absolute world yaw radians, zero points tool X along world X. Requires 54 remaining steps.',dict(
 frame=dict(type='string',enum=['world','current_tcp','snapshot_tcp']),xyz_m=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3),yaw_world_rad=dict(type='number',minimum=-math.pi,maximum=math.pi),snapshot_id=dict(type='string',description='Include only for snapshot_tcp')),['frame','xyz_m','yaw_world_rad']),
 tool('gripper','12 steps. Open or close only. No position hold, check measured displacement.',dict(command=dict(type='string',enum=['open','close'])),['command']),
 tool('observe','Sample fresh agent and wrist views and body.',{},[]),
 tool('read_body_state','Read measured body without new images.',{},[])]
tasks={'jaw':'Close the empty gripper once then reopen it. Do not move the arm intentionally. Report both measured gaps and whether the arm drifted.',
       'tcp':'Move once by +20 mm on the current local tool X axis, using current_tcp and absolute yaw 0 rad. Do not change grip. Report the measured world displacement.'}
def view(s):
    content=[dict(type='text',text=json.dumps(dict(snapshot=s.snapshot,body=s.current())))]
    for c in CAMS:
        b=io.BytesIO();Image.fromarray(s.arm.data[c]).save(b,format='PNG')
        content.extend([dict(type='text',text=c),dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()))])
    return dict(role='user',content=content)

def run(s,key,start):
    used=0
    msgs=[dict(role='system',content='Panda simulation interface test. At most one tool call per response. Wait for actual feedback. Finish with a plain text report. At most 4 responses including final report and 100 physical steps including reset. Body eef in world metres, quaternion xyzw, gap_m metres. This empty-hand diagnostic allows only the requested motion type, one move within 30 mm and yaw within +/-0.20 rad OR two gripper operations. Observations allowed.'),
          dict(role='user',content=tasks[key]),view(s)]
    def send(w):
        nonlocal used
        from harness01.context import count
        n=count(w)
        if used+n+w['max_tokens']>20000 or time.monotonic()-start>210:return dict(error='budget')
        c=http.client.HTTPConnection('127.0.0.1',11439,timeout=75)
        try:
            s.event('request',turn=i,prompt=n)
            c.request('POST','/v1/chat/completions',json.dumps(w),{'Content-Type':'application/json'})
            raw=c.getresponse().read()
            (s.arm.run/f'{i}.response').write_bytes(raw)
            result=json.loads(raw)
            used+=result['usage']['total_tokens']
            s.delivery(w,result)
            return result
        finally:c.close()
    for i in range(1,5):
        before=s.current()
        out=invoke(dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=4096,messages=msgs,tools=tools),s.arm.run,send)
        if 'error' in out:return out['error']
        choice=out['choices'][0];msg=choice['message'];msgs.append(msg)
        if choice['finish_reason']=='length':return 'truncated'
        calls=msg.get('tool_calls') or []
        if not calls:return 'text'
        if len(calls)!=1:return 'multiple_no_dispatch'
        if time.monotonic()-start>280:return 'deadline'
        c=calls[0];cid=c['id'];f=c['function'];name=f['name'];args=json.loads(f['arguments'])
        if not isinstance(cid,str) or not cid or cid in s.seen:return 'invalid_id'
        if name not in ('observe','read_body_state'):
            allowed=(key=='jaw' and name=='gripper' and s.log.op<2)
            if key=='tcp' and name=='move' and not s.log.op:
                try:
                    goal=resolve(args,before,s.snapshot)
                    allowed=math.dist(goal['xyz'],before['eef'])<=.030 and abs(args['yaw_world_rad'])<=.20
                except (TypeError,ValueError,OverflowError):pass
            if not allowed:
                s.event('scope_stop',turn=i,call_id=cid)
                return 'outside_probe'
        res=s.call(cid,name,args,before['id'])
        data=dict(res)
        if 'body' in res:
            data['measured_world_delta_m']=[a-b for a,b in zip(res['body']['eef'],before['eef'])]
        msgs.append(dict(role='tool',tool_call_id=cid,content=json.dumps(data)))
        if s.unknown:return 'unknown'
        if name=='observe' and res['status']=='read':msgs.append(view(s))
    return 'turn_budget'

if __name__=='__main__':
    key=sys.argv[1];assert key in tasks
    start=time.monotonic()
    with Path('../../R01/wire07/'+key+'.id').open('x') as record:
        arm=Arm(dict(fixture14=3302,initial=0));print(arm.run.name,file=record)
    try:
        s=Session(arm,'qwen4','self',100)
        try:
            stop=run(s,key,start)
            s.event('stop',reason=stop,elapsed=time.monotonic()-start)
            print(key,stop,s.current()['steps'])
        finally:s.close()
    finally:arm.close()
