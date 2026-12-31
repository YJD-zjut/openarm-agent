"""Render confirmed historical records together without changing body state or goals.

Only transforms the existing, *already admitted* indexed history. No raw
sensor/evaluation access. Preserve all rows and recall indices. No task score.
"""
import json
import re


def pack(x):
    return json.dumps(x,separators=(',',':'),allow_nan=False)


def layout(wire, where='tail'):
    if where not in ('near','tail'):
        raise ValueError('layout')
    ms=wire['messages']
    if len(ms)<4 or ms[1]['role']!='user' or ms[2]['role']!='user':return wire,()
    head,_,goal=ms[1].get('content','').partition(': ') if isinstance(ms[1].get('content'),str) else ('','','')
    if head!='Active goal (same ID denotes continuation)':return wire,()
    text=ms[2].get('content')
    if not isinstance(text,str) or not text.startswith('Historical references (not active instructions).'):return wire,()
    title,sep,raw=text.partition('record. ')
    if not sep:return wire,()
    # The existing history uses an explicit cutoff on mixed-goal summaries.
    # Never infer that cutoff from the task text or the command language.
    try:
        refs,end=json.JSONDecoder().raw_decode(raw)
        identity=json.loads(goal.splitlines()[0])['event_id']
        if not re.fullmatch('[a-f0-9]{32}/[0-9]+',identity):return wire,()
        cut=re.findall(r'(?m)^Active goal received at original message index (\d+)\. Earlier records predate it\.$',raw[end:])
        if len(cut)!=1 or not isinstance(refs,list) or not refs:return wire,()
        start=int(cut[0])
        indices,rows=[],[]
        for ref in refs:
            index=ref['index']
            if type(index)!=int or (indices and index<=indices[-1]):return wire,()
            indices.append(index)
            if index>start and 'historical_boundary_only' in ref:
                if (not isinstance(ref.get('execution'),str) or
                    not ref['execution'].startswith(identity.split('/')[0]+'/') or
                    not isinstance(ref['historical_boundary_only'],dict)):
                    return wire,()
                rows.append(ref)
        if not rows:return wire,()
        # Column encoding preserves exact values; absent and null must differ.
        def table(items):
            columns=list(dict.fromkeys(k for r in items for k in r))
            return dict(columns=columns,rows=[[r.get(k) for k in columns] for r in items],
                        missing=[[k for k in columns if k not in r] for r in items])
        fields=[dict(index=v['index'],**v['historical_boundary_only']) for v in rows]
        if any('index' in v['historical_boundary_only'] for v in rows):return wire,()
        body=table(fields)
        content=('Past body feedback for goal '+identity+'. Indexed by original message. '
                 'Measured TCP (not object), fingers and contact at earlier boundaries. '
                 'Not instructions, a current snapshot, or a task judgment. '+pack(body))
        directory=[{k:v for k,v in r.items() if k!='historical_boundary_only'} if r['index']>start else r for r in refs]
        keep=dict(ms[2],content=title+sep+pack(directory)+raw[end:])
        msg=dict(role='user',content=content)
        rest=[*ms[:2],keep,*ms[3:]]
        # Same words, same evidence, just different placement.
        rest.insert(3 if where=='near' else len(rest),msg)
        return dict(wire,messages=rest),tuple(f['index'] for f in fields)
    except (TypeError,ValueError,KeyError,IndexError):
        return wire,()


def unpack(message):
    """Offline check: recover even missing-vs-null keys."""
    tab=json.loads(message['content'].partition('a task judgment. ')[2])
    return {row['index']:{k:v for k,v in row.items() if k!='index' and k not in absent}
            for values,absent in zip(tab['rows'],tab['missing'],strict=True)
            for row in [dict(zip(tab['columns'],values,strict=True))]}


class ReceiptView:
    def prepare_context(self,payload,spent):
        wire=super().prepare_context(payload,spent)
        if (self.unknown or self.readonly or self.diagnostic or self.log.inflight or
            not self.active_task_event):
            return wire
        out,refs=layout(wire,self.receipt_view)
        if not refs:return wire
        from harness01.context import compact
        from r01_v2_count import count
        from r04b_window import room,SLACK,WINDOW
        n=count(dict(compact(out),max_tokens=4096))
        fits=n+4096+SLACK<=WINDOW
        self.event('receipt_view',location=self.receipt_view,refs=refs,task=self.active_task_event,
                   selected=fits,prompt=n)
        return dict(out,max_tokens=room(n)) if fits else wire
