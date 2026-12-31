"""Opt-in Basalt stream transport. Server collector remains the native source of truth."""
import http.client
import json
from pathlib import Path
import subprocess
from time import monotonic_ns
from .cell import Cell


def discard(session):
    cell=getattr(session,'pending_cell',None)
    if cell is not None:
        session.pending_cell=None
        cell.cancel()


def receive(session,turn,source,save):
    """No body handle enters the prefix evaluator. Reject incomplete streams."""
    discard(session)
    frames=[]
    ids={}
    names={}
    first=None
    done=False
    finish=None
    request_id=None
    for raw in source:
        save.write(raw)
        if not raw.strip() or raw.startswith(b':'):continue
        if not raw.startswith(b'data:'):raise ValueError('unexpected SSE framing')
        part=raw[5:].strip()
        if part==b'[DONE]':
            done=True
            break
        if finish is not None:raise ValueError('stream after finish')
        item=json.loads(part)
        if item.get('error'):raise ValueError('stream service error')
        if not request_id:request_id=item['id']
        if not request_id or item['id']!=request_id or item['model']!='qwen4':
            raise ValueError('mixed response')
        choice,=item['choices']
        if choice.get('index',0)!=0:raise ValueError('unexpected stream index')
        finish=choice.get('finish_reason')
        delta=choice['delta']
        frames.append(item)
        if first is None and (delta.get('content') or delta.get('tool_calls') or delta.get('reasoning_content')):
            first=monotonic_ns()
        for tc in delta.get('tool_calls') or []:
            idx=tc['index']
            if type(idx)!=int or idx<0:raise ValueError('tool index')
            if tc.get('id'):
                if idx in ids:raise ValueError('repeated stream id')
                ids[idx]=tc['id']
            fn=tc.get('function') or {}
            names[idx]=names.get(idx,'')+(fn.get('name') or '')
            if idx or names[idx]!='workspace' or not ids.get(idx):continue
            if session.unknown or session.readonly or session.log.inflight:continue
            if getattr(session,'pending_cell',None) is None:
                session.pending_cell=Cell(ids[idx],session.saved,session.deadline,session.event,
                       output_alias=getattr(session,'output_alias',False),limits=getattr(session,'sandbox_limits',None),
                       echo_value=getattr(session,'echo_value',False))
            session.pending_cell.feed(fn.get('arguments') or '')
    end=monotonic_ns()
    if not (done and finish and frames and frames[-1].get('usage')):
        raise ValueError('unfinished SSE receipt')
    if names.keys()!=ids.keys() or len(set(ids.values()))!=len(ids):
        raise ValueError('unbound tool identity')
    # Exactly the same collector as the installed backend. No interpreter/library
    # changes to the physical environment. Retain original wire and SSE separately.
    data=subprocess.check_output(['/usr/bin/python3','-IB',str(Path(__file__).with_name('collect.py'))],
                                 input=json.dumps(frames,allow_nan=False).encode())
    result=json.loads(data)
    final=result['choices'][0]
    calls=final['message'].get('tool_calls',[])
    if len(calls)!=1 or calls[0]['function']['name']!='workspace' or finish!='tool_calls':
        discard(session)
    if finish=='tool_calls' and [c['id'] for c in calls]!=[ids[k] for k in sorted(ids)]:
        raise ValueError('collector mismatch')
    session.event('stream_end',turn=turn,response_id=request_id,first_token_ns=first,
                  completed_ns=end,frames=len(frames),finish=finish,collected_ns=monotonic_ns())
    return data


def send(session,turn,raw,left,*,timeout=75):
    wait=left if timeout is None else min(timeout,left)
    c=http.client.HTTPConnection('127.0.0.1',11439,timeout=None if wait==float('inf') else wait)
    try:
        with (session.arm.run/f'{turn}.sse').open('xb') as archive:
            session.event('stream_send',turn=turn,send_ns=monotonic_ns())
            c.request('POST','/v1/chat/completions',raw,{'Content-Type':'application/json'})
            r=c.getresponse()
            if r.status!=200:
                data=r.read()
                archive.write(data)
                return r.status,data
            return r.status,receive(session,turn,r,archive)
    except BaseException as exc:
        discard(session)
        session.event('stream_abort',turn=turn,reason=type(exc).__name__,no_resubmit=True)
        raise
    finally:
        c.close()
