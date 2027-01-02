"""F282. Drive the original PyRUA-Lean high-water logic with the actual draft.

Runs during local preparation, before writing the request or entering infer.
Only whole groups of exact historical camera observations may change.
"""
from .upstream.kv_window import count_images_in_messages


def preflight(q,source,window,receipts,read,measure):
    # When no group could leave, avoid a second rendering and keep the
    # ordinary engine accounting path. Use the library's own predicate.
    manager=window.manager
    if not manager.would_compact(source,last_prompt_tokens=manager.max_prompt_tokens+1):
        return q,dict(reason='no_image_pressure_candidate')
    expected=measure(q)
    if expected is None or not manager.would_compact(source,last_prompt_tokens=expected):
        return q,dict(reason='not_triggered',measured=expected)
    # Source still includes pre-task-projection tool contents for exact
    # parent verification. The system catalogue is appended later. Keep
    # the fully rendered tool, system, code and user texts as supplied.
    projected,detail=window.apply(source,receipts,read,current_tokens=expected)
    messages=list(q['messages'])
    for j,(a,b,m) in enumerate(zip(source,projected,messages,strict=True)):
        if a==b:
            continue
        if (a!=m or m['role']!='user' or not count_images_in_messages([m])
                or not isinstance(b['content'],str)):
            raise ValueError('unexpected image group or rendering')
        messages[j]=b
    return dict(q,messages=messages),dict(measured=expected,**detail)
