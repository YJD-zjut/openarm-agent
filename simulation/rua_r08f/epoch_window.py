"""Keep exact past receipt renderings while the current prompt still fits.

Adapts PyRUA-Lean 7dcd9856 _DuplexTranscript append-only epochs to Native:
the immutable log is authoritative, only an older rendering of that *same*
tool result may survive between requests. All other projection changes,
including retiring an image, win. Never edits the ledger, controller or tools.
"""
from copy import deepcopy
from hashlib import sha256
import json
from .task_window import boundary


def key(value):
    return sha256(json.dumps(value,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def header(q):
    return key({k:v for k,v in q.items() if k!='messages'})


def eligible(previous,hist,q):
    messages=q['messages']
    old=previous['messages']
    n=len(old)
    if len(messages)!=len(hist) or not n or n>=len(hist) or previous['header']!=header(q):
        return [],'contract'
    if boundary(hist)>=n or any(m.get('role')=='user' and isinstance(m.get('content'),str)
                                for m in hist[n:]):
        return [],'instruction'
    # Require exact *unprojected* source continuity and at least one new
    # result. This excludes same-input retries and a changed earlier call.
    if not any(m.get('role')=='tool' for m in hist[n:]) or previous['source']!=key(hist[:n]):
        return [],'source'
    changed=[]
    for i,a in enumerate(old):
        b=messages[i]
        if a==b:continue
        if (set(a)!=set(b) or set(b)!={'role','content','tool_call_id'}
                or a['role']!='tool' or b['role']!='tool' or hist[i]['role']!='tool'
                or not a['tool_call_id'] or a['tool_call_id']!=b['tool_call_id']
                or a['tool_call_id']!=hist[i].get('tool_call_id')
                or not isinstance(a['content'],str) or not isinstance(b['content'],str)
                or len(a['content'])<len(b['content'])):
            return [],'projection'
        changed.append(i)
    return changed,'changed' if changed else 'append'


class Epoch:
    def __init__(self,manager):
        self.manager=manager
        self.previous=None

    def project(self,hist,q,measure):
        prev=self.previous
        changed,why=eligible(prev,hist,q) if prev else ([], 'initial')
        meta=dict(reason=why,retained=[])
        if changed:
            candidate=list(q['messages'])
            for j in changed:
                candidate[j]=prev['messages'][j]
            length=measure(dict(q,messages=candidate))
            meta.update(measured=length)
            # Use the existing local vision manager's planning reserve.
            # No truncation. At pressure fall back to the full linked policy.
            if type(length) is int and 0<length<=self.manager.max_prompt_tokens:
                q=dict(q,messages=candidate)
                meta.update(reason='retained',retained=changed)
            else:
                meta.update(reason='pressure')
        self.previous=dict(header=header(q),source=key(hist),messages=deepcopy(q['messages']))
        return q,meta
