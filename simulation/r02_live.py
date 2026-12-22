"""Single motion-time decision, read-only inference thread, protected writer."""
import base64,io,json,time,sys
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import numpy as np
from r01_a11 import validate_batch, tools
from r01_v2_agent import send_http,sha,count,usage,check
from r02_fixed import read,main

SYSTEM = """Panda simulation. A previously commanded move to world [0.076,-0.09,0.20] m, yaw 0, is in progress at image acquisition. Decide ONE next action after it finishes. Frame may be historical. The hand stays open during any waiting and can drift. Images are agentview then wrist. Body eef is world metres, quat xyzw, velocity is prior 50 ms finite difference in world m/s. Use observe for a new pair, read_body_state for current measurements, or move to an absolute world viewpoint (frame world only; local displacement and snapshot targets unavailable in this in-flight interface). You may also end with a plain text judgment or abstention. Do not assume the move has succeeded."""
TASK = "Inspect the tall orange-red bottle with the light gray cap. Determine whether the open fingers will be aligned with it for a later descent. Do not touch or grasp anything."

def message(frame):
    state={k:frame[k].tolist() for k in ('time','eef','quat','velocity','jaw')}
    content=[dict(type='text',text=json.dumps(state,allow_nan=False))]
    for c in ('agentview','robot0_eye_in_hand'):
        rgb=frame[c]
        if rgb.shape!=(384,384,3) or not np.ptp(rgb):
            raise ValueError('bad capture')
        buf=io.BytesIO()
        Image.fromarray(rgb).save(buf,format='PNG')
        content.append(dict(type='image_url',image_url=dict(url='data:image/png;base64,'+
                              base64.b64encode(buf.getvalue()).decode())))
    return dict(role='user',content=content)

def infer(run):
    info=read(run)
    with np.load(run/'tap.npz') as tap:
        image=message(tap)
    wire=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=4096,
              messages=[dict(role='system',content=SYSTEM),dict(role='user',content=TASK),image],
              tools=[tools[i] for i in (0,2,3)])
    return request(run,wire,info,1,0)

def reads_or_single(choice):
    calls=choice['message']['tool_calls']
    if len(calls)==1:return validate_batch(choice,{})
    batch=[validate_batch(dict(choice,message=dict(choice['message'],tool_calls=[c])),{})[0] for c in calls]
    if (len(batch)!=2 or len({c[0] for c in batch})!=2 or
        {c[1] for c in batch}!={'observe','read_body_state'} or any(c[2] for c in batch)):
        raise ValueError('unsupported batch')
    return batch

def request(run,wire,info,turn,spent,*,paired=False,open_context=False,engine_room=False,allow_none=False):
    if allow_none and not engine_room:raise ValueError('None profile only for explicit engine-window trials')
    if engine_room:
        from r04b_window import room
        if not open_context:raise ValueError('engine room only for independent live trials')
        wire=dict(wire,max_tokens=room(count(wire,allow_none=allow_none)))
    raw=json.dumps(wire).encode()
    (run/f'{turn}.wire').write_bytes(raw)
    audit={}
    n=count(wire,audit,output_limit=wire["max_tokens"],adaptive=engine_room,engine_window=engine_room,allow_none=allow_none)
    if open_context:
        if not 0<n<=32768-wire['max_tokens'] or spent<0:raise ValueError('context')
    else:check(n,spent)
    info.update(wire=sha(raw),audit=audit,send_ns=time.monotonic_ns())
    (run/f'inflight-{turn}.json').write_text(json.dumps(info))
    status,data=send_http(raw,float("inf"),timeout=None) if engine_room else send_http(raw,75 if open_context else 40)
    info.update(response_ns=time.monotonic_ns(),http=status,response_sha=sha(data))
    (run/f'{turn}.response').write_bytes(data)
    out=json.loads(data)
    info['spent']=usage(n,out,output_limit=wire['max_tokens']) if engine_room else usage(n,out)
    if out['usage']['completion_tokens']>wire['max_tokens']:raise ValueError('output overflow')
    if status!=200 or out.get('model')!='qwen4' or out.get('error'):
        raise ValueError('model response')
    choice,=out['choices']
    msg=choice['message']
    if msg['role']!='assistant':
        raise ValueError('role')
    if msg.get('tool_calls'):
        if paired:
            call,*extra=reads_or_single(choice)
            if extra:info['extra_reads']=extra
        else:call,=validate_batch(choice,{})
    elif choice['finish_reason']=='stop' and isinstance(msg.get('content'),str) and msg['content'].strip():
        call=None
    else:
        raise ValueError('incomplete decision')
    info.update(ready_ns=time.monotonic_ns(),call=call)
    (run/f'candidate-{turn}.json').write_text(json.dumps(info))
    return info

def handoff(s,c):
    state=s.current()
    if s.unknown or state['locked'] or not state['contact_checks']['empty']:
        raise RuntimeError('not clear')
    if c['call'] is None:
        return 'answer'
    cid,name,args=c['call']
    if name not in ('observe','move','read_body_state') or (name=='move' and args.get('frame')!='world'):
        return 'unsupported_candidate'
    s.source='self'
    result=s.actor(cid,name,args)
    return result['status']

def trial(s,mode):
    run=s.arm.run
    s.source='replay'
    with ThreadPoolExecutor(1) as pool:
        f=pool.submit(infer,run) if mode=='D2' else None
        r=s.actor('prefix','move',dict(frame='world',xyz_m=[.076,-.09,.2],yaw_world_rad=0))
        boundary=time.monotonic_ns()
        if r['status']!='motion_completed':
            raise RuntimeError('prefix stopped')
        if f is None:
            f=pool.submit(infer,run)
        for i in range(20):
            if mode=='D0' or f.done():
                break
            if s.current()['locked'] or not s.current()['contact_checks']['empty']:
                raise RuntimeError('idle unavailable')
            s.source='deterministic'
            if s.actor('idle'+str(i),'gripper',dict(command='open'))['status']!='motion_completed':
                raise RuntimeError('idle stopped')
        if mode!='D0' and not f.done():
            raise TimeoutError('no candidate within wait budget')
        c=f.result()
        s.event('inflight_candidate',prefix_end_ns=boundary,**c)
        start=s.current()['steps']
        status=handoff(s,c)
        s.event('handoff_result',status=status,start=start,end=s.current()['steps'])
        print(json.dumps(dict(mode=mode,ready_ms=(c['ready_ns']-boundary)/1e6,
            send_ms=(c['send_ns']-boundary)/1e6,spent=c['spent'],call=c['call'],
            status=status,start=start,end=s.current()['steps'])))

if __name__=='__main__':
    main(sys.argv[1],trial)
