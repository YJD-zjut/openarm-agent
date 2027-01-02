"""Optional OpenArm adapter to PyRUA-Lean's unmodified vision-window manager.

The native transcript, response bodies, image artifacts and tool grants stay
intact. Only *whole* superseded image sets that can be retrieved by the same
session may leave the next model input. This does not grant motion authority.
"""
import base64
from hashlib import sha256
import json
import re

from .cell_view import EXPLICIT, exact
from .journal import observation
from .upstream.kv_window import HysteresisVisionWindow, count_images_in_messages


def public_reader(sim):
    """Check the same immutable bytes available via the two read-only tools."""
    from rua_r04b.review import fetch
    from rua_r08m.foundation.signals import recall
    def read(kind,key,name):
        v=fetch(sim,key,name) if kind=='snapshot' else recall(sim.run,key,name)
        if v['executed'] is not False or v['action_snapshot'] is not False:
            raise ValueError('historical view binding')
        return v['_images'][1]['image_url']['url']
    return read


def identify(messages,j,receipts):
    """No inference from image count alone. Never condense an explicit read."""
    if j<2 or messages[j].get('role')!='user' or not isinstance(messages[j].get('content'),list):
        return None
    a,t=messages[j-2:j]
    calls=a.get('tool_calls') or []
    if (a['role']!='assistant' or len(calls)!=1 or calls[0]['function']['name']!='workspace'
            or t['role']!='tool' or t.get('tool_call_id')!=calls[0]['id']):
        return None
    parent=calls[0]['id']
    value=receipts.get(parent)
    if (not isinstance(value,dict) or value.get('status') not in ('program_returned','interrupted')
            or value.get('halted') or value.get('execution_unknown')):
        return None
    children=value.get('components') or []
    if not children or any(c['tool'] in EXPLICIT or not exact(receipts.get(c['id']),c['result'])
                          or c['result'].get('execution_unknown') or c['result'].get('halted')
                          or c['result'].get('status') in ('in_flight','unknown','execution_unknown')
                          for c in children):
        return None
    # The ordinary ledger may have condensed the text of an older receipt.
    shown=json.loads(t['content'])
    if not exact(value,shown):
        from .cell_view import display,eligible,archived
        if (not (eligible(value) or archived(value)) or
            not any(exact(shown,display(parent,value,mode=k)) for k in ('older','receipts'))):
            return None
    images=messages[j]['content']
    if sum(c['images'] for c in children)*2!=len(images):
        return None
    sources=observation([(c['tool'],c['result']) for c in children],images)
    if not sources or any(not re.fullmatch('[0-9a-f]{32}',str(k)) for _,k in sources):
        return None
    return parent,tuple(map(tuple,sources))


def urls(message):
    return [p['image_url']['url'] for p in message['content'] if p['type']=='image_url']


def link(sources):
    names={'snapshot':'review_snapshot(snapshot_id','feedback':'review_feedback(evidence_id'}
    return 'Archived D415/D435 RGB, historical only. '+' '.join(
        f'{names[kind]}="{key}", camera=...)' for kind,key in sources)


class VisionWindow:
    def __init__(self):
        from r04b_window import WINDOW,SLACK
        # Use the upstream 14/4 image defaults. Our local engine is smaller
        # than the hosted profile. Its 4096-token planning reserve only
        # triggers projection. It never truncates a response or removes tools.
        self.manager=HysteresisVisionWindow(max_prompt_tokens=WINDOW-SLACK-4096)
        self.prior={}
        self.prompt=0

    def apply(self,messages,receipts,read,*,current_tokens=None):
        out=list(messages)
        sets={}
        last={}
        pict=[j for j,m in enumerate(messages) if count_images_in_messages([m])]
        for j in pict:
            binding=identify(messages,j,receipts)
            if not binding:
                continue
            sets[j]=binding
            for kind,key in binding[1]:
                last[kind]=j
        protected=set(last.values())
        newest=max((j for j,m in enumerate(messages) if m['role']=='assistant'),default=-1)
        protected.update(j for j in pict if j>newest)
        records=[]
        def replace(j,new):
            parent,sources=sets[j]
            values=urls(messages[j])
            # Bind the entire group by content and by receipt identity across
            # rerenderings of the journal. IDs alone are insufficient.
            digests=tuple(sha256(base64.b64decode(u.split(',',1)[1],validate=True)).hexdigest()
                          for u in values)
            if new:
                try:
                    recovered=[read(kind,key,camera) for kind,key in sources
                               for camera in ('d415','d435')]
                except (KeyError,OSError,ValueError,TypeError,IndexError):
                    return
                if values!=recovered:return
                self.prior[sets[j]]=digests
            if self.prior.get(sets[j])!=digests:return
            out[j]=dict(messages[j],content=link(sources))
            records.append(dict(parent=parent,sources=sources,image_sha=digests,new=new))
        for j,k in sets.items():
            if j not in protected and k in self.prior:
                replace(j,False)
        tokens=self.prompt if current_tokens is None else current_tokens
        proposal,triggered=self.manager.maybe_compact(out,last_prompt_tokens=tokens)
        if triggered:
            for j,k in sets.items():
                # A cut through a synchronized multi-view set demotes none of it.
                if (j not in protected and k not in self.prior and
                        not count_images_in_messages([proposal[j]])):
                    replace(j,True)
        return out,dict(triggered=triggered,previous_tokens=self.prompt,groups=records,
                        before=count_images_in_messages(messages),after=count_images_in_messages(out))
