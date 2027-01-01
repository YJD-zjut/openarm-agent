"""Optional first post-motion wire view. Same journal, plus existing highlights.

No task, policy, motion labels, additional sensor acquisitions or timing gates.
The original in-flight and final images stay in their original order. Use only
the reversible public view, never the private run index to *select* evidence.
"""
import json
from rua_r08m.foundation.signals import recall
from rua_r08m.foundation.native import Native


def candidates(messages,receipts):
    """Only linked completed receipts in the current tool exchange.

    Full modes, explicit queries, old ledger entries, and authorizations stay
    untouched. Intermediate frames are those already selected by highlights().
    """
    last=next((m for m in reversed(messages) if m['role']=='assistant'),{})
    current={c['id'] for c in last.get('tool_calls') or []}
    if not current:
        return
    offered=set()
    for idx,m in enumerate(messages):
        key=m.get('tool_call_id')
        if m['role']!='tool' or key not in current or key not in receipts:
            continue
        source=receipts[key]
        v=json.loads(m['content'])
        seq=v.get('sequence') or {}
        attempt=v.get('attempt_id')
        if (not attempt or len(seq.get('samples') or [])<3 or seq.get('camera')!='d415'
            or source.get('attempt_id')!=attempt or source.get('status')!='completed' or v.get('status')!='completed'
            or any(v.get(k) or source.get(k) for k in ('partial','halted','execution_unknown'))):
            continue
        # The native sender follows this tool with its public viewing strip.
        frames=messages[idx+1:idx+2]
        if not frames or frames[0]['role']!='user' or not isinstance(frames[0].get('content'),list):
            continue
        previous=frames[0]['content']
        anchors=[n for n,x in enumerate(previous) if x.get('text')=='in motion d415']
        if len(anchors)!=1:
            continue
        samples=seq['samples']
        # Bind every compressed row back to the unprojected immutable receipt.
        originals=source['sequence']['samples']
        if samples[0]!=originals[0] or samples[-1]!=originals[-1]:
            raise ValueError('inconsistent anchors')
        for row in samples[1:-1]:
            t,sid,_=row
            if row not in originals[1:-1]:
                raise ValueError('unbound sample')
            if sid not in offered:
                offered.add(sid)
                yield idx+1,attempt,t,sid


def enrich(run,messages,receipts):
    """Insert historical chest frames before the current final image only."""
    out=list(messages)
    selected=[]
    for idx,attempt,t,sid in candidates(messages,receipts):
        obs=recall(run,sid,'d415')
        if (obs['attempt_id']!=attempt or obs['sim_s']!=t or obs['evidence_id']!=sid
                or obs['action_snapshot'] or obs['executed']):
            raise ValueError('wrong evidence')
        label,image=obs['_images']
        entry=out[idx]
        content=list(entry['content'])
        slot=next((i for i,x in enumerate(content) if x.get('text')=='d415'),None)
        if slot is None:
            continue
        content[slot:slot]=[dict(label,text=label['text']+f' at {t} s (not live)'),image]
        out[idx]=dict(entry,content=content)
        selected.append(sid)
    return out,selected


def interface(base):
    class WithHighlights(getattr(base,'runtime_class',Native)):
        def prepare(self,i,data,hist):
            current=super().prepare(i,data,hist)
            if self.window!='journal':
                return current
            view,selected=enrich(self.sim.run,current['messages'],self.receipts)
            if selected:
                self.emit('historical_highlights',turn=i,evidence=selected)
                return dict(current,messages=view)
            return current

    class Glance(base):
        runtime_class=WithHighlights
    return Glance
