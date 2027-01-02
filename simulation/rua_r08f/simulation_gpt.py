"""Exchange only actor-visible simulation data. No API credentials in this process."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic_ns

from .gpt_link import ACCOUNTING,BUDGET,MODEL,OUTPUT,TRIALS,check_request
from .upstream.tools_body import build_openai_tools_body


def deployment():
    return dict(id=MODEL,provider='configured simulation service',protocol='chat/completions',
                output_limit=OUTPUT,requests=BUDGET,accounting_ceiling=ACCOUNTING,
                server_capacity=None,currency_cost=None)


def adapt(q,turn):
    from .desktop import hashes
    if (q.get('profile')!='openarm-g-native' or q.get('model')!='qwen4'
            or q.get('reasoning_effort')!='low' or 'max_tokens' in q):
        raise ValueError('unregistered actor profile')
    stream=q.get('stream',False)
    if not stream and not (len(q['messages'])==2 and
            q['messages'][0]['content'].startswith('OpenArm right arm.') and len(hashes(q['messages']))==2):
        raise ValueError('invalid draft')
    rec=dict(image_sha=hashes(q['messages']),expected=None)
    if turn>=BUDGET:
        return None,rec
    # study.run's logical request labels are archived as-is. Only this body
    # reaches the service. No local reasoning traces, profile or temperature.
    messages=[{k:v for k,v in m.items() if k in ('role','content','tool_call_id','tool_calls')}
              for m in q['messages']]
    options=dict(stream=stream)
    if stream:
        options.update(stream_options=dict(include_usage=True))
    data=build_openai_tools_body(model=MODEL,messages=messages,tools=q['tools'],
             temperature=None,max_tokens=OUTPUT,extra_body=options,reasoning_effort='low')
    check_request(data)
    return data,rec


def account(out):
    u=out['usage']
    p,c,t=[u[k] for k in ('prompt_tokens','completion_tokens','total_tokens')]
    if (not all(type(k) is int and k>0 for k in (p,c,t)) or c>OUTPUT or
            p+c!=t or t>ACCOUNTING or out['model']!=MODEL):
        raise ValueError('external accounting')


def send(session,turn,wire):
    from .stream import discard,receive
    code=Path(__file__).with_name('gpt_link.py')
    streaming=wire['stream']
    if streaming:
        session.service_model=MODEL
        session.event('stream_send',turn=turn,send_ns=monotonic_ns())
    try:
        with subprocess.Popen(['/usr/bin/python3','-IB',str(code),str(turn)],
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE) as child:
            if streaming and getattr(session,'idle_clock',None):
                session.idle_clock.wait_ready(child.stdout)
            header=child.stdout.readline()
            if not header:
                raise EOFError('no transport status')
            status=int(header)
            if status!=200:
                return status,b''
            if streaming:
                with (session.arm.run/f'{turn}.sse').open('xb') as f:
                    body=receive(session,turn,child.stdout,f)
            else:
                body=child.stdout.read()
            if child.wait()!=0:
                raise RuntimeError('transport ended abnormally')
            return status,body
    except BaseException as exc:
        if streaming:
            discard(session)
            session.event('stream_abort',turn=turn,reason=type(exc).__name__,no_resubmit=True)
        raise


def audit(job,i,q,record,wire,resp,raw):
    from .desktop import enc
    from rua_r08m.foundation.controls import check_sensor
    actual,meta=adapt(q,i)
    rid=record['client_request_id']
    assert record['input_sha']==sha256(enc(q)).hexdigest()
    assert record['image_sha']==meta['image_sha']
    if actual is None:
        assert not record['submitted'] and record['terminal']==resp['error']=='external_budget'
        return
    assert wire==enc(actual) and record['sha256']==sha256(wire).hexdigest()
    delivery=json.loads((job/'requests'/f'{i}.delivery').read_bytes())
    assert delivery['sha256']==record['sha256'] and delivery['invocation'] and delivery['pid']>0
    assert record['terminal']=='received' and record['status']==200
    assert record['received_ns']<=record['submit_ns']<=record['reply_ns']
    assert record['reply_sha']==sha256(raw).hexdigest() and record['usage']==resp['usage']
    assert resp==dict(json.loads(raw),profile=q['profile'],capacity=ACCOUNTING,client_request_id=rid)
    account(resp)
    for m in actual['messages']:
        if m['role']=='tool':
            check_sensor(json.loads(m['content']))


if __name__=='__main__':
    from .desktop import start
    if sys.argv[1] not in TRIALS:
        raise ValueError('unregistered GPT run')
    geometry='observed' if sys.argv[1] in ('R08OF316','R08OF381') else 'seeded'
    start(sys.argv[1],'samples','receipts',geometry,TRIALS[sys.argv[1]],workspace='coder',external=True)
