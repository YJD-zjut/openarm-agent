"""Stable notebook contract and append-only historical indices.

PyRUA-Lean checks the whole prefix before reuse. A change of snapshot status,
historical projection, method or task starts a new epoch. All original views,
receipts and indices stay on the wire. No prediction or control runs here.
"""
from dataclasses import dataclass
import json

from harness01.context import compact
from rua_r05.archive_prompt import DUAL, SAVED, DETAIL
from .upstream.prefix_digest import _messages_prefix_digest as digest

LABEL='Archive index only. Historical data, no task or action authority.'


def split_header(head):
    if head.get('role')!='system':return None
    text=head['content']
    before,sep,rest=text.partition(DUAL)
    if not sep:return None
    pos=len(before)
    try:
        for key in (DUAL,SAVED,DETAIL):
            if not text.startswith(key,pos):continue
            values,pos=json.JSONDecoder().raw_decode(text,pos+len(key))
            if not isinstance(values,list):return None
            expected=str if key==SAVED else int
            if not all(type(v) is expected for v in values):return None
    except ValueError:
        return None
    # Only contiguous, generated fields at the known position. Keys may
    # contain punctuation or even a literal copy of one of the markers.
    return dict(head,content=before+text[pos:]),text[len(before):pos]


@dataclass(frozen=True)
class Anchor:
    n: int
    prefix: bytes
    indices: tuple
    rendered: bytes


def project(wire,anchor=None):
    head,*tail=wire['messages']
    split=split_header(head)
    if split is None:return wire,None
    head,data=split
    source=compact(dict(messages=[head,*tail]))['messages']
    n=len(source)
    indices=()
    if (anchor and n>anchor.n and source[anchor.n]['role']=='assistant'
            and digest(source[:anchor.n])==anchor.prefix):
        indices=anchor.indices
    # Values are kept as historical data, never spliced into assistant
    # reasoning, tool returns or the initiating user request.
    indices+=((n,data),)
    messages=[head,*tail]
    for at,entry in reversed(indices):
        messages.insert(at,dict(role='user',content=LABEL+entry))
    result=dict(wire,messages=messages)
    return result,Anchor(n,digest(source),indices,digest(compact(result)['messages']))


def sized(wire,anchor,count,window,slack):
    # Old index-only copies can be discarded first. Never evict image or
    # receipt evidence to make room for a cache optimization.
    base=wire
    while True:
        w,a=project(base,anchor)
        n=count(dict(compact(w),max_tokens=4096))
        if not a or n+4096+slack<=window:return w,a,n
        if len(a.indices)==1:
            return base,None,count(dict(compact(base),max_tokens=4096))
        anchor=None


class StableDirectory:
    """The directory only chains through accepted, matching deliveries."""
    directory_anchor=None
    pending_directory=None

    def place_index(self,wire):
        from r01_v2_count import count
        from r04b_window import room,WINDOW,SLACK
        w,a,n=sized(wire,self.directory_anchor,count,WINDOW,SLACK)
        self.pending_directory=a
        self.event('notebook_directory',entries=len(a.indices) if a else 0,
                   prefix=a.prefix.hex() if a else None,projected_tokens=n)
        return dict(w,max_tokens=room(n))

    def delivery(self,wire,response):
        super().delivery(wire,response)
        a=self.pending_directory
        self.pending_directory=None
        self.directory_anchor=(a if a and response.get('choices') and not response.get('error')
                               and digest(compact(wire)['messages'])==a.rendered else None)
