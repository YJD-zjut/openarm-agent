"""Reversible projection from logged workspace RPCs to the native context view.

Never changes original messages, skills, saved values, observations or permissions.
Only successful, fully bound cells are eligible. Prefer a duplicate reference
over truncation and anchor images by *type*, never just the number of pictures.
"""
import json

from rua_r08m.foundation.context import compact, index, scan
from .journal import known, observation
from .prior import concise

EXPLICIT={'review_snapshot','full_receipt','review_feedback','read_watch_images','observation_window'}


def exact(a,b):
    # bools, integers and floats are distinct in a Python program.
    return compact(a)==compact(b)


def display(parent,receipt,*,mode='native'):
    """Use the existing native scan on each child. The original parent and
    child remain independently retrievable. Do not promote model-authored
    output to a tool fact; alias only identical, nontrivial JSON."""
    kids=[]
    out=receipt['output']
    for item in receipt['components']:
        cid=item['id']
        result=item['result']
        if ('result' in out and len(compact(out['result']))>len(cid)+40
                and exact(out['result'],result)):
            out=dict(out,**{'result_equals_full_receipt':cid})
            del out['result']
        if mode!='alias':
            msg=dict(role='tool',tool_call_id=cid,content=compact(result))
            value=json.loads(scan([msg],{cid:result})[0]['content'])
            if mode=='past':
                shorter=concise(result,cid)
                if len(compact(shorter))<len(compact(value)):
                    value=shorter
            item=dict(item,result=value)
        kids.append(item)
    return dict(receipt,output=out,components=kids,full_receipt=parent)


def eligible(item):
    return (item.get('status')=='program_returned' and known(item) and
            item.get('components') and 'error' not in item['output'] and
            all(known(x['result']) and x['tool'] not in EXPLICIT and
                not isinstance(x['result'].get('error'),str) and
                x['result'].get('status') not in ('rejected','not_started','stopped')
                for x in item['components']))


def project(messages,receipts,*,mode='index'):
    """Re-use the native archive on known single-RPC batches. Its temporary
    source mapping never appears in the actor transcript. Multi-result turns
    preserve all their photographs, including intervening samples."""
    out=list(messages)
    temp=list(messages)
    changes={}
    tools={}
    latest=-1
    for j,m in enumerate(messages):
        if m.get('role')=='assistant':
            tools.update({c['id']:c['function']['name'] for c in (m.get('tool_calls') or [])})
        if m.get('role')!='tool':
            continue
        key=m['tool_call_id']
        v=receipts.get(key)
        if not v or not known(v):
            continue
        if v.get('attempt_id') and v.get('motion_readback'):
            latest=j
        if (tools.get(key)!='workspace' or not eligible(v) or
                not exact(json.loads(m['content']),v) or
                not all(exact(receipts.get(c['id']),c['result']) for c in v['components'])):
            continue
        if any(c['result'].get('attempt_id') and c['result'].get('motion_readback')
               for c in v['components']):
            latest=j
        changes[j]=(key,v)
        if mode!='index' or len(v['components'])!=1 or not j or j+1==len(messages):
            continue
        child,=v['components']
        prior=messages[j-1]
        pics=messages[j+1]
        calls=prior.get('tool_calls') or []
        if (prior['role']!='assistant' or len(calls)!=1 or calls[0]['id']!=key or
                pics.get('role')!='user' or not isinstance(pics['content'],list) or
                not observation([(child['tool'],child['result'])],pics['content'])):
            continue
        # Recognize a subcall snapshot/feedback in the existing projection.
        temp[j-1]=dict(prior,tool_calls=[dict(calls[0],function=dict(name=child['tool']))])
        temp[j]=dict(m,content=compact(child['result']))
    if not changes:
        return messages
    if mode=='index':
        for j,(before,after) in enumerate(zip(messages,index(temp),strict=True)):
            if (before['role']=='user' and isinstance(before.get('content'),list) and
                    isinstance(after.get('content'),str) and after['content'].startswith('Archived D415/D435 RGB')):
                out[j]=after
    last=max(changes)
    for j,(key,v) in changes.items():
        old=j<latest and j<last
        packet=display(key,v,mode='past' if mode=='index' and old else mode)
        val=compact(packet)
        if len(val)<len(out[j]['content']):
            out[j]=dict(out[j],content=val)
    return out
