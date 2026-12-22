"""Reinstate only the actual native read request and the matching sample receipt."""
import json
from hashlib import sha256


def attach(run,wire,previous,turn,source):
    if previous['epoch']!=turn-1 or source['run']!=run.name or previous['source']['run']!=run.name:
        raise ValueError('review lineage')
    raw=(run/f'{turn-1}.response').read_bytes()
    if sha256(raw).hexdigest()!=previous['response_sha']:
        raise ValueError('changed response')
    choice,=json.loads(raw)['choices']
    call,=choice['message']['tool_calls']
    f=call['function']
    args=json.loads(f['arguments'])
    if (not call['id'] or f['name']!='review_at' or args['step']!=source['step']
            or not isinstance(previous['call'],(tuple,list))
            or (call['id'],f['name'],args)!=tuple(previous['call'])):
        raise ValueError('review request mismatch')
    reply=dict(status='read',step=source['step'],source='recorded pick sample')
    history=[dict(role='assistant',content=None,tool_calls=[call]),
             dict(role='tool',tool_call_id=call['id'],content=json.dumps(reply))]
    ms=wire['messages']
    return dict(wire,messages=[*ms[:-1],*history,ms[-1]])
