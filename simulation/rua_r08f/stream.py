"""Opt-in Basalt stream transport. Server collector remains the native source of truth."""
import http.client
import json
from pathlib import Path
import subprocess
import queue
import threading
from time import monotonic_ns
from .cell import Cell


def discard(session):
    cell=getattr(session,'pending_cell',None)
    if cell is not None:
        session.pending_cell=None
        cell.cancel()


def unique(items):
    row=dict(items)
    if len(row)!=len(items):
        raise ValueError('ambiguous duplicate JSON member')
    return row


def _collect(source,save,publish,*,early=None,used=(),model='qwen4'):
    """Only immutable stream inputs. No reference to a body in the producer."""
    eligible=True
    role=None
    last_payload=finish_ns=None
    frames=[]
    trailing=None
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
        item=json.loads(part,object_pairs_hook=unique)
        if item.get('error'):raise ValueError('stream service error')
        if not request_id:request_id=item['id']
        if not request_id or item['id']!=request_id or item['model']!=model:
            raise ValueError('mixed response')
        if finish is not None:
            if (model!='qwen4' and item['choices']==[] and item.get('usage')
                    and trailing is None and not frames[-1].get('usage')):
                trailing=item
                continue
            raise ValueError('stream after finish')
        choice,=item['choices']
        if choice.get('index',0)!=0:raise ValueError('unexpected stream index')
        finish=choice.get('finish_reason')
        delta=choice['delta']
        if finish:
            finish_ns=monotonic_ns()
        if delta.get('content') or delta.get('tool_calls') or delta.get('reasoning_content'):
            last_payload=monotonic_ns()
        if delta.get('role'):
            if role and role!=delta['role']:
                raise ValueError('unstable role')
            role=delta['role']
        eligible=eligible and not finish and not delta.get('function_call')
        if early is not None and (not eligible or request_id in used):
            early.set()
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
            fragment=fn.get('arguments') or ''
            if early is not None:
                if (idx or tc.get('type','function')!='function' or
                        (fragment and (not ids.get(idx) or names[idx]!='workspace'))):
                    early.set()
            if idx or names[idx]!='workspace' or not ids.get(idx):continue
            if early is not None and (role!='assistant' or not isinstance(request_id,str)
                                      or not isinstance(ids[idx],str)):
                early.set()
            publish((ids[idx],fragment,request_id,len(frames),monotonic_ns()))
    end=monotonic_ns()
    if early is not None:
        early.set()
    if trailing is not None:
        # F202. The raw usage-only frame remains in .sse. Basalt's native
        # collector expects usage on the last choice-bearing packet.
        frames[-1]=dict(frames[-1],usage=trailing['usage'])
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
    if finish=='tool_calls' and [c['id'] for c in calls]!=[ids[k] for k in sorted(ids)]:
        raise ValueError('collector mismatch')
    desc=dict(response_id=request_id,first_token_ns=first,completed_ns=end,
              frames=len(frames)+int(trailing is not None),finish=finish,collected_ns=monotonic_ns())
    if early is not None:
        desc.update(last_payload_ns=last_payload,finish_ns=finish_ns)
    if model!='qwen4':
        desc.update(service_model=model,separate_usage=trailing is not None)
    return data,calls,desc


def _start_producer(source,save,out_q,meta,done_ev,used,model):
    # Adapted from DAGroup-PKU/PyRUA-Lean duplex_runtime._start_producer
    # (Apache-2.0, see upstream/README.md). Preserve Basalt framing/usage.
    def _producer():
        try:
            meta['result']=_collect(source,save,out_q.put,early=done_ev,used=used,model=model)
        except BaseException as exc:
            meta['error']=exc
        finally:
            done_ev.set()
            out_q.put(None)
    th=threading.Thread(target=_producer,name='rua-sse-reader',daemon=True)
    th.start()
    return th


def next_piece(session,fragments):
    clock=getattr(session,'idle_clock',None)
    return clock.next_piece(fragments) if clock else fragments.get()


def receive(session,turn,source,save):
    """The reader drains the wire while the original owner handles all RPCs."""
    discard(session)
    admit=getattr(session,'admit',None)
    model=getattr(session,'service_model','qwen4')
    done=threading.Event()

    def consume(event):
        cid,fragment,rid,frame,received_ns=event
        blocked=session.unknown or session.readonly or session.log.inflight
        if blocked:
            # An already issued RPC can itself trigger isolation. Only drain
            # the remaining wire into that halted cell to reconcile its ID.
            active=getattr(session,'prefix',None)
            if (active is None or getattr(active,'cell',None) is not getattr(session,'pending_cell',None)
                    or not getattr(active,'cell',None) or 'stop' not in (active.cell.pending or {})):
                return
        if getattr(session,'pending_cell',None) is None:
            session.pending_cell=Cell(cid,session.saved,session.deadline,session.event,
                   output_alias=getattr(session,'output_alias',False),limits=getattr(session,'sandbox_limits',None),
                   echo_value=getattr(session,'echo_value',False),
                   variables=getattr(session,'cell_variables',None),
                   data_inspection=getattr(session,'data_inspection',False))
        cell=session.pending_cell
        if cell.cid!=cid:
            raise ValueError('unstable workspace identity')
        cell.feed(fragment)
        if not blocked and admit and not done.is_set() and cell.pending and 'call' in cell.pending:
            admit(turn,cell,done,rid,frame,received_ns)

    try:
        bound=False
        if admit:
            out_q=queue.Queue()
            meta={}
            th=_start_producer(source,save,out_q,meta,done,frozenset(session.used),model)
            try:
                while (event:=next_piece(session,out_q)) is not None:
                    if 'error' not in meta:
                        consume(event)
            finally:
                done.set()
                th.join()
            if 'error' in meta:
                raise meta['error']
            data,calls,desc=meta['result']
            bound=session.reconcile(turn,calls,desc)
        else:
            data,calls,desc=_collect(source,save,consume,model=model)
        if not bound and (len(calls)!=1 or calls[0]['function']['name']!='workspace' or desc['finish']!='tool_calls'):
            discard(session)
        session.event('stream_end',turn=turn,**desc)
        return data
    except BaseException:
        discard(session)
        raise


def send(session,turn,raw,left,*,timeout=75):
    wait=left if timeout is None else min(timeout,left)
    c=http.client.HTTPConnection('127.0.0.1',11439,timeout=None if wait==float('inf') else wait)
    try:
        with (session.arm.run/f'{turn}.sse').open('xb') as archive:
            session.event('stream_send',turn=turn,send_ns=monotonic_ns())
            c.request('POST','/v1/chat/completions',raw,{'Content-Type':'application/json'})
            if getattr(session,'idle_clock',None):
                session.idle_clock.wait_ready(c.sock)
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
