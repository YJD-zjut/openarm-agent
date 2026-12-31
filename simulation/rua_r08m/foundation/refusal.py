"""New cognition after a *received parser refusal*. This is never a tool call.

Only the pinned BoundService can prove a matching delivery. The bridge labels
a parse failure partial even when it has the complete EOS-terminated raw
generation. Reject all other failures and never re-submit the old request.
"""
from rua_r05m.session_binding import BoundService, REVISION
from deploy.monitor.open_worker import PROFILE


def parser_refusal(r):
    try:
        u=r['usage']
        p,c,n=u['prompt_tokens'],u['completion_tokens'],u['total_tokens']
        return (r.get('error')=='format_error' and r.get('profile')==PROFILE and
                r['model']=='Qwen3.5-4B' and r['revision']==REVISION and
                'choices' not in r and not r.get('service_terminal') and
                not r.get('partial') and r.get('generation_complete',True) is True and
                r['stop']=='<|im_end|>' and isinstance(r['reason'],str) and
                isinstance(r['raw'],str) and r['raw_with_special'].endswith(r['stop']) and
                all(type(x) is int and x>0 for x in (p,c,n,r['capacity'])) and
                n==p+c<=r['capacity'] and p==r['prompt_tokens'] and
                r['available_tokens']==r['capacity']-p and
                len(r['token_ids'])==c and all(type(x) is int and x>=0 for x in r['token_ids']))
    except (TypeError, KeyError, AttributeError):
        return False


def confirmed(model,r):
    if not isinstance(model,BoundService) or not parser_refusal(r):
        return False
    try:
        p=model.latest_progress
        key=r['client_request_id']
        bridge=r['bridge_request_id']
        return (model.blocked is True and r.get('delivery')=='reply_received' and
                key==model.last_request_id and bridge in model.seen and
                p['identity']==dict(model.endpoint,request_id=key,bridge_id=bridge,run_id=model.run_id)
                and p['phase']=='failed' and p['generated_tokens']==len(r['token_ids']))
    except (TypeError, KeyError, AttributeError):
        return False


def notice(r):
    # Keep malformed markup inert, including special tokens in user-supplied arguments.
    import json
    msg=json.dumps(dict(parser_error=r['reason'],rejected_text=r['raw']),ensure_ascii=False)
    return ('Runtime feedback about your last output. No calls were parsed or executed. '
            'Tool argument values must be literal JSON. You may decide again or finish. '
            +msg.replace('<','\\u003c').replace('>','\\u003e'))
