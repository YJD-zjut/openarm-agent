"""Restricted A0-V2 Qwen4 counter. Python system helper loads only Basalt frontend."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic_ns
import hashlib
import json
from pathlib import Path
import subprocess
import sys

# Basalt serve/handler.py::_tokenize depends on content and parse_special.
# Only the segmented encoder is eligible. Always render and check each wire,
# including the flat, image, service-order, budget and actual-usage checks.
_active = ContextVar('one_preflight', default=None)


@contextmanager
def token_batch():
    cache = {}
    stats = dict(segment_posts=0, reused_segments=0)
    handle = _active.set((cache, stats))
    start = monotonic_ns()
    try:
        yield stats
    finally:
        _active.reset(handle)
        cache.clear()
        stats['elapsed_ns'] = monotonic_ns()-start


def _segment(post, content, special):
    batch = _active.get()
    if batch is None:
        return post('/tokenize', dict(content=content, parse_special=special))['tokens']
    cache, stats = batch
    key = (special, content)
    if key in cache:
        stats['reused_segments'] += 1
        return cache[key]
    stats['segment_posts'] += 1
    ids = post('/tokenize', dict(content=content, parse_special=special))['tokens']
    cache[key] = tuple(ids)
    return cache[key]


def spans():
    sys.path.insert(0,str(Path.home()/'openarm_agent/openarm-rua-local/runtime/basalt'))
    from serve.frontend import openai_to_messages
    from serve.models.qwen4 import Qwen4Template
    m,t,k=openai_to_messages(json.load(sys.stdin))
    print(json.dumps(Qwen4Template().render_spans(m,t,**k)))

def count(w, audit=None, *, output_limit=4096, text_diagnostic=False, adaptive=False, engine_window=False, allow_none=False, native_openarm=False):
    from harness01.context import post, count as flat
    ceiling = 32768-8 if engine_window else 4096
    if type(allow_none)is not bool:raise ValueError('explicit boolean profile gate required')
    if type(output_limit) is not int or w.get('reasoning_effort') not in (('low','none')if allow_none else ('low',)) or w.get('tool_choice') or (not 1<=output_limit<=ceiling if adaptive else output_limit not in (1024,4096)) or w.get('max_tokens')!=output_limit:
        raise ValueError('outside V2 contract')
    old=flat(w,native_openarm=True) if native_openarm else flat(w)  # validates model, PNG dimensions and number of placeholders
    p,plain,cuts=json.loads(subprocess.check_output(['/usr/bin/python3',__file__],
        input=json.dumps(w).encode(),timeout=10))
    actual=post('/apply-template',w)['prompt']
    if p!=actual:
        from r01_template_order import align
        ordered=align(w,p,actual)
        p,plain,cuts=json.loads(subprocess.check_output(['/usr/bin/python3',__file__],
            input=json.dumps(ordered).encode(),timeout=10))
        # Require exact re-rendering, including segment boundaries and control
        # tokens, and a stable server result. Never waive arbitrary drift.
        if p!=actual or p!=post('/apply-template',w)['prompt']:
            raise ValueError('renderer mismatch')
        if audit is not None:
            audit['server_tool_order']=[t['function']['name'] for t in ordered['tools']]
    start=0
    ids=[]
    parts=[]
    for end in sorted(set(cuts+[len(p)])):
        special=[start,end] not in plain
        seq=_segment(post,p[start:end],special)
        parts.append([start,end,special,len(seq)])
        ids.extend(seq)
        start=end
    images=p.count('<|image_pad|>')
    if start!=len(p) or (images != 0 if text_diagnostic else not images) or ids.count(248056)!=images:
        raise ValueError('invalid segments or pads')
    n=len(ids)+((300 if native_openarm else 144)-1)*images
    if engine_window and n+output_limit>ceiling:
        raise ValueError('engine reserve exceeded')
    if audit is not None:
        audit.update(flat=old,segments=parts,images=images,expected=n,
                     template=hashlib.sha256(p.encode()).hexdigest())
    return n

def check(n,spent):
    if not 0<n<=32768-4096 or not 0<=spent<=100000-n-4096:
        raise ValueError('budget')

def usage(n,out,*,output_limit=4096):
    u=out['usage']
    a,b,c=[u[k] for k in ('prompt_tokens','completion_tokens','total_tokens')]
    if not all(type(x) is int for x in (a,b,c)) or a!=n or type(output_limit) is not int or not 0<=b<=output_limit<=32768-n or a+b!=c:
        raise ValueError('token_count_drift')
    return c

if __name__=='__main__':
    spans()
