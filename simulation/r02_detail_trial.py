"""H2 isolated information selection, no movement."""
import json,sys,base64,io
from PIL import Image
from r02_fixed import main
from r02_detail import capture,CAMS
from r01_a11 import validate_batch,TOOLS
from r01_short import tool,view
from r01_v2_agent import compact,count,check,usage,send_http,sha

detail=tool('detail','Fresh 384x384 native crop from 768 camera at same simulation time. Select center in the current 384 view, clamped to keep full crop. Returns image and measured center surface.',TOOLS[-1]['function']['parameters']['properties'],['snapshot_id','camera','x','y'])
def trial(s,mode):
    run=s.arm.run
    msgs=[dict(role='system',content='Panda visual inspection. Choose one available read per turn or answer in plain text. At most four responses. No motion. Pixel origin upper left, x right y down. Do not invent unreadable text.'),
          dict(role='user',content='Which visible bottle has a light gray cap? Describe its appearance and report any readable label text, distinguishing observation from guesswork.'),view(s)]
    spent=0
    for turn in range(1,5):
        w=compact(dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=4096,
                       tools=[*TOOLS[2:],detail],messages=msgs))
        raw=json.dumps(w).encode()
        (run/f'{turn}.wire').write_bytes(raw)
        audit={}
        n=count(w,audit)
        check(n,spent)
        s.event('preflight',turn=turn,wire=sha(raw),spent=spent,**audit)
        status,data=send_http(raw,45)
        (run/f'{turn}.response').write_bytes(data)
        out=json.loads(data)
        s.delivery(w,out)
        spent+=usage(n,out)
        s.event('charge',turn=turn,spent=spent,status=status)
        if status!=200 or out.get('model')!='qwen4' or out.get('error'):
            raise ValueError('response')
        choice,=out['choices']
        m=choice['message']
        if m['role']!='assistant':
            raise ValueError('role')
        if not m.get('tool_calls'):
            if choice['finish_reason']!='stop' or not m.get('content'):
                raise ValueError('incomplete')
            s.event('answer',turn=turn,text=m['content'])
            print(turn,spent,m['content'])
            return
        cid,name,a=validate_batch(choice,s.snapshot)[0] if len(m['tool_calls'])==1 else (None,None,None)
        print(turn,spent,name,a,flush=True)
        msgs.append(m)
        extra=None
        if name=='detail' and cid not in s.seen:
            s.seen.add(cid)
            ref=s.log.decide(s.log.obs,'self',dict(call_id=cid,name=name,args=a,state_id=s.current()['id']))
            result,tile=capture(s,a)
            buf=io.BytesIO()
            Image.fromarray(tile).save(buf,format='PNG')
            content=buf.getvalue()
            result['tile_sha256']=sha(content)
            s.event('detail',decision=ref,result=result)
            s.feedback(cid,result)
            extra=dict(role='user',content=[dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(content).decode()))])
        elif name in ('observe','read_body_state','surface_point'):
            result=s.actor(cid,name,a)
            if name=='observe' and result['status']=='read':
                extra=view(s)
        else:
            raise ValueError('unsupported or duplicate call')
        msgs.append(dict(role='tool',tool_call_id=cid,content=json.dumps(result)))
        if extra:
            msgs.append(extra)
    raise RuntimeError('budget exhaustion')
if __name__=='__main__':
    main('D0',trial)
