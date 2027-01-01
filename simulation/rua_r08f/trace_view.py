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


def interface(base):
    from rua_r08m.foundation.native import Native
    class Annotated(getattr(base,'runtime_class',Native)):
        def prepare(self,i,data,hist):
            q=super().prepare(i,data,hist)
            if self.window!='journal':
                return q
            output,info=project(q['messages'])
            if info is None:
                return q
            self.emit('same_op_view',turn=i,attempt=info['attempt_id'],sources=info['evidence_ids'])
            return dict(q,messages=output)
    class WithView(base):
        runtime_class=Annotated
    return WithView
