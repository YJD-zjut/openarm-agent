"""Alternate view of public measurements, restricted to a fresh same-op photograph.

Like the compact state projection in PyRUA-Lean skydive/duplex_runtime.py
(a99f7520, L2315), attach read-only telemetry at an existing observation.
Here transpose *already shown* static-ray histories. No event classification,
tool feedback rewrite, motion policy, hidden state or side-model summary.
"""
import json
from rua_r08m.foundation.context import compact
from .journal import known


def columns(v,snapshot):
    """Return the same measurements by region, never fill gaps or relabel."""
    if not (known(v) and known(snapshot) and v.get('status')=='completed' and
            v.get('attempt_id') and snapshot.get('snapshot_id') and
            v.get('operation_number')==snapshot.get('operation_number')):
        return
    clock=snapshot['clock']
    end=v['feedback_end']
    projected=end['reprojected']
    seq=v['sequence']
    anchor=seq['anchor_snapshot']
    if not (anchor and anchor==projected['snapshot']==v['observation_before']
            and anchor==clock['previous_query'][0] and anchor!=snapshot['snapshot_id']
            and seq['camera']=='d415' and end['attempt_id']==v['attempt_id']
            and v['motion_readback']['end_s']==clock['sample_s']):
        return
    rows=seq['samples']+[[end['sim_s'],end['evidence_id'],projected['patches']]]
    if (len(rows)<2 or any(b[0]<a[0] for a,b in zip(rows,rows[1:])) or
            len(set(s[1] for s in rows))!=len(rows)):
        return
    result=[]
    for col in zip(*(s[2] for s in rows),strict=True):
        track=[]
        for data in col:
            if len(data)==2 and data[0]==0:
                track.append(None)
            elif len(data)==5 and data[0]>0:
                track.append([data[2],data[3],data[4]])
            else:
                return
        result.append(track)
    if not result:
        return
    return dict(attempt_id=v['attempt_id'],anchor_snapshot=anchor,at_s=projected['at_s'],
                sample_s=[s[0] for s in rows],evidence_ids=[s[1] for s in rows],
                by_source_patch=result)


PREFIX=('Prior D415 measurements from the preceding motion only (selected samples; '
        'last column at return). Same public data grouped by source region. '
        'Each entry is [median depth difference mm, original RGB, observed RGB]; '
        'null means no valid depth. Static rays, not tracked identities or continuous coverage. ')


def project(messages):
    """An optional text legend on an existing photo, not another observation."""
    try:
        prior,pictures,request,result,now=messages[-5:]
        if [m['role'] for m in messages[-5:]]!=['tool','user','assistant','tool','user']:
            return messages,None
        if not isinstance(pictures['content'],list) or not isinstance(now['content'],list):
            return messages,None
        call,=request['tool_calls']
        if (call['id']!=result.get('tool_call_id') or call['function']['name']!='get_robot_snapshot'
            or [x.get('text') for x in now['content'][::2]]!=['d415','d435']
            or [x.get('type') for x in now['content']]!=['text','image_url']*2):
            return messages,None
        measurements=columns(json.loads(prior['content']),json.loads(result['content']))
        if not measurements:
            return messages,None
        text=dict(type='text',text=PREFIX+compact(measurements))
        return [*messages[:-1],dict(now,content=[*now['content'],text])],measurements
    except (IndexError,KeyError,TypeError,ValueError,AttributeError):
        return messages,None


REMINDER='Original user request (verbatim, not a new instruction): '


def quote_request(messages,instructions,original):
    """Bind only an unambiguous, single original request to a fresh evidence panel.

    Mimic PyRUA-Lean duplex_runtime.py:1225 (a99f7520) for the append,
    not its lifecycle: one transient copy, never appended to the transcript.
    Do not quote a receipt, a proposed task, or a superseded request.
    """
    if (not isinstance(original,str) or not original.strip() or instructions!=[original]
            or len(messages)<3 or messages[1]!=dict(role='user',content=original)):
        return messages
    last=messages[-1]
    content=last.get('content')
    if (last.get('role')!='user' or not isinstance(content,list) or not content or
            not content[-1].get('text','').startswith(PREFIX)):
        return messages
    return [*messages[:-1],dict(last,content=[*content,dict(type='text',text=REMINDER+original)])]


def interface(base,*,quote=False):
    from rua_r08m.foundation.native import Native
    class Annotated(getattr(base,'runtime_class',Native)):
        def prepare(self,i,data,hist):
            q=super().prepare(i,data,hist)
            if self.window!='journal':
                return q
            output,info=referenced(q["messages"],self.receipts)
            if info is None:
                return q
            if quote:
                revised=quote_request(output,self.instructions,self.actor.initial_user_task)
                if revised is not output:
                    self.emit('task_copy',turn=i,attempt=info['attempt_id'])
                    output=revised
            self.emit('same_op_view',turn=i,attempt=info['attempt_id'],sources=info['evidence_ids'])
            return dict(q,messages=output)
    class WithView(base):
        runtime_class=Annotated
    return WithView


def referenced(messages,receipts):
    """Bind each *region*, not object identity, to the original visible surface.

    Keep the two old operating modes unchanged. No controller handles, truth,
    natural-language guesses, downstream labels or model-private text here.
    """
    _,info=project(messages)
    if not info:
        return messages,None
    try:
        anchor=info['anchor_snapshot']
        # Only original normal camera results, not historical full-receipt
        # echoes. Multiple matches are ambiguous, fall back to normal journal.
        ref,=[v for v in receipts.values() if v.get('snapshot_id')==anchor
              and v.get('surfaces',{}).get('d415') and v.get('clock',{}).get('sample_s') is not None]
        v=json.loads(messages[-5]['content'])
        if (not known(ref) or ref['operation_number']+1!=v['operation_number'] or
                round(ref['clock']['sample_s'],6)!=info['at_s']):
            return messages,None
        groups=[]
        for j,(row,series) in enumerate(zip(ref['surfaces']['d415'],info['by_source_patch'],strict=True)):
            if any(len(row[k])!=n for k,n in [('rgb',3),('span',2),('uv',2)]):
                return messages,None
            # Measurements may be on a subset of rays, so show both initial
            # regions and per-sample reference colours instead of equating them.
            groups.append(dict(original_region=j,initial_RGB=row['rgb'],center_px=row['uv'],
                         span_m=row['span'],samples=series))
        if not groups:
            return messages,None
        body={k:v for k,v in info.items() if k!='by_source_patch'}
        body['regions']=groups
        last=messages[-1]
        text=dict(type='text',text=PREFIX+compact(body))
        return [*messages[:-1],dict(last,content=[*last['content'],text])],body
    except (IndexError,KeyError,TypeError,ValueError,AttributeError):
        return messages,None
