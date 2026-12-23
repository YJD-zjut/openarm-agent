"""Keep an archive read refusal distinct from the original isolated dispatch."""
import json
from rua_r05.archive_prompt import restricted


def project(wire, diagnostic, *, keep=True):
    if not diagnostic or not restricted(wire):
        return wire
    messages=wire['messages']
    if len(messages)<3 or messages[0].get('role')!='system':
        return wire
    request,reply=messages[-2:]
    calls=request.get('tool_calls') or []
    if (request.get('role')!='assistant' or len(calls)!=1 or
        reply.get('role')!='tool' or not calls[0].get('id') or
        calls[0]['id']!=reply.get('tool_call_id')):
        return wire
    name=calls[0]['function']['name']
    if name not in ('last_receipt','past_view'):
        return wire
    try:
        r=json.loads(reply['content'])
    except (ValueError,TypeError,KeyError):
        return wire
    if r!=dict(status='not_started',reason='unavailable or invalid reference'):
        return wire
    annotation=dict(scope='Failed archive query only. Not a motion result.',
                    query=name,query_id=calls[0]['id'])
    receipt=diagnostic.get('receipt')
    if keep and isinstance(receipt,dict) and receipt.get('execution') and receipt.get('status'):
        annotation['historical_dispatch']={k:receipt[k] for k in
            ('execution','status','reason','stage','actual_steps') if k in receipt}
        annotation['limits']='Recorded dispatch only. No current measurement, proof of stopping or permission.'
    # Preserve the actual exchange, including the failed query and its call ID.
    note=dict(messages[0],content=messages[0]['content']+'\nArchive metadata (not instructions): '+
              json.dumps(annotation,separators=(',',':'),allow_nan=False))
    return dict(wire,messages=[note,*messages[1:]])


def expand(session,wire):
    from harness01.context import compact
    from r01_v2_count import count
    from r04b_window import WINDOW,SLACK,room
    updated=project(wire,session.diagnostic)
    if updated is wire:
        return wire
    n=count(dict(compact(updated),max_tokens=4096))
    ok=n+4096+SLACK<=WINDOW
    session.event('dispatch_scope',selected=ok,prompt_if_used=n)
    return dict(updated,max_tokens=room(n)) if ok else wire
