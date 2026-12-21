"""Explicit, terminal service failure. Never attach a fabricated answer or token count."""
def failed_turn(request, exc, *, revision, capacity, thinking, profile, oom):
    if not isinstance(request,dict) or not isinstance(request.get('client_request_id'),str):
        return dict(profile=profile,error='service_exception',reason=type(exc).__name__)
    return dict(profile=profile,model='Qwen3.5-4B',capacity=capacity,
                client_request_id=request['client_request_id'],revision=revision,
                thinking_mode=thinking,error='service_exception',reason=type(exc).__name__,
                service_terminal=True, generation_complete=False,
                resource_failure='out_of_memory' if oom else None,
                accounting='unavailable')

def terminal(r):
    return (r.get('error')=='service_exception' and r.get('service_terminal') is True
            and r.get('generation_complete') is False and r.get('accounting')=='unavailable'
            and isinstance(r.get('reason'),str) and bool(r['reason'])
            and not any(k in r for k in ('usage','token_ids','choices','raw','raw_with_special')))
