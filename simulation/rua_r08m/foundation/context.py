"""Lossless archive, selectable actor window. Never alter original receipts or requests."""
import json


def compact(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(',',':'))


def index(messages):
    """Keep currently relevant observations in full, replace superseded images by source.

    Only known bundles with a specific retrieval method can be indexed. Keep all
    explicit recalls. No fixed number of observations, turns or tokens.
    """
    calls={}
    sources={}
    rows={}
    images={}
    latest={}
    for i,m in enumerate(messages):
        for c in m.get('tool_calls') or ():
            calls[c['id']]=c['function']['name']
        if m['role']!='tool':
            continue
        key=m['tool_call_id']
        name=calls.get(key)
        obj=json.loads(m['content'])
        rows[i]=(key,name,obj)
        if name=='get_robot_snapshot' and obj.get('snapshot_id'):
            sources[i]=('snapshot',obj['snapshot_id'],obj.get('clock',{}).get('sample_s'))
        elif obj.get('feedback_end',{}).get('evidence_id'):
            e=obj['feedback_end']
            sources[i]=('feedback',e['evidence_id'],e['sim_s'])
        if i in sources and i+1<len(messages):
            # In study.run image messages are combined per batch. Never guess
            # association for a batch with several calls.
            prior=messages[i-1]
            if prior['role']!='assistant' or len(prior.get('tool_calls') or [])!=1:
                continue
            im=messages[i+1]
            v=im['content']
            if im['role']!='user' or not isinstance(v,list):
                continue
            labels=[z.get('text') for z in v[::2]]
            keys=[sources[i]]
            early=obj.get('feedback_during')
            if early and len(v)==8 and sources[i][0]=='feedback':
                keys.insert(0,('feedback',early['evidence_id'],early['sim_s']))
                expected=['in motion d415','in motion d435','d415','d435']
            else:
                expected=['d415','d435']
            if (labels!=expected or len(v)!=2*len(expected) or
                    any(z.get('type')!='image_url' for z in v[1::2])):
                continue
            images[i+1]=keys
            latest[sources[i][0]]=i
    out=[]
    for i,m in enumerate(messages):
        if i in images and i-1<latest[images[i][0][0]]:
            labels=[]
            for kind,sid,seconds in images[i]:
                tool='review_snapshot' if kind=='snapshot' else 'review_feedback'
                key='snapshot_id' if kind=='snapshot' else 'evidence_id'
                labels.append(f'Archived D415/D435 RGB at {seconds} sim s. {tool}({key}={sid}, camera) for original pixels.')
            m=dict(m,content=' '.join(labels))
        if i in rows:
            key,name,r=rows[i]
            # Successful old snapshots can be read back in full, including geometry.
            if (name=='get_robot_snapshot' and i+1 in images and
                    i<latest.get('snapshot',0) and not r.get('error')):
                r={k:v for k,v in r.items() if k in ('snapshot_id','operation_number','slide_m',
                         'tcp_position_base_m','clock','measured_slider_m','measured_reference')}
                r.update(history=True,full_receipt=key)
            m=dict(m,content=compact(r))
        out.append(m)
    return out


def draft_wire(primary, instruction, tool, args, sample, images):
    """Same deployed model and legal tool schemas. Historical sample only, no dispatch."""
    return dict(primary, messages=[dict(role='system',content=(
        'OpenArm right arm. You are making a provisional decision during your own operation. '
        'This sample precedes the result. Propose a next tool call if useful, or state your intent or uncertainty. '
        'Your proposal is NOT dispatched. The subsequent decision will have the actual outcome. '
        'Base +Z up, TCP +Z points to fingertips. One slider in mm, close target 12, open 44. '
        'A position is not proof of load. Images do not create action snapshots.')),
        dict(role='user',content=[dict(type='text',text=compact(dict(user_tasks=instruction,
            active=dict(tool=tool,arguments=args),observation=sample))),*images])])


def visual_wire(primary, instruction, tool, args, sample, images):
    """Small perception request, like the R06 MotionReview. It has no action authority.

    Native actor still receives both original images and its full legal tool list.
    Do not supply experiment conditions, desired answer or reference labels.
    """
    return dict(primary,tools=[],messages=[
        dict(role='system',content='OpenArm right arm. Read only. Briefly describe what is visible '
             'in this in-motion sample that matters to the requested task. Note uncertainty. '
             'No result is known yet. Do not issue commands.'),
        dict(role='user',content=[dict(type='text',text=compact(dict(
            tasks=instruction,active=dict(tool=tool,arguments=args),sample=sample))),*images])])
