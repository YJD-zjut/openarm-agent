"""Present completed workspace results from a prior instruction as a ledger.

StreamRUA's history prefix pins the initial task and the active tail. Here both
are retained, together with *all* code, dialogue, exceptions and archive IDs.
Only already superseded, retrievable successful tool replies can be indexed.
This is a wire projection. It has no authority over the simulator or workspace.
"""
import json
from rua_r08m.foundation.context import compact
from .cell_view import eligible, exact, display
from .prior import concise


def boundary(hist):
    # In the raw pilot history, observations are arrays. Never infer a new
    # instruction from a string produced by image or tool compression.
    return max((i for i,(a,b) in enumerate(zip(hist,hist[1:]),1)
                if a.get('role')=='assistant' and not a.get('tool_calls')
                and b.get('role')=='user'
                and all(isinstance(x.get('content'),str) and x['content'].strip()
                        for x in (a,b))),default=0)


def summary(key,receipt):
    rows=[]
    for c in receipt['components']:
        r=c['result']
        v=concise(r,c['id'])
        # The parent returns all original child IDs and the complete output.
        # Keep direct physical evidence and retrieval IDs in the model view.
        row=dict(tool=c['tool'])
        for field in ('status','attempt_id','operation_number','snapshot_id','sample_s',
                      'sim_s','reason','executed','dispatched','partial','halted',
                      'route_found','nominal_route_found','solution_found','dispatchable',
                      'validation_stage','refresh_required','motion_readback','scene_changes','surface_span'):
            if field in v:
                row[field]=v[field]
        if 'motion_readback' not in row:
            for field in ('measured_slider_m','tcp_position_base_m'):
                if field in v:
                    row[field]=v[field]
        for field in ('feedback_during','feedback_end'):
            if field in v:
                row[field]=v[field]['evidence_id']
        rows.append(row)
    return dict(historical=True,full_receipt=key,status=receipt['status'],calls=rows)


def _project(hist,messages,receipts,issued):
    cut=boundary(hist)
    if not cut or len(hist)!=len(messages):
        return messages,[]
    camera=motion=last=-1
    pairs=[]
    seen=set()
    for j,(m,v) in enumerate(zip(hist,messages,strict=True)):
        if m['role']!=v['role']:
            return messages,[]
        if m['role']!='tool':
            if (m['role']=='assistant' or isinstance(m.get('content'),str) and m['role']=='user') and m!=v:
                return messages,[]
            continue
        key=m['tool_call_id']
        calls=hist[j-1].get('tool_calls') or []
        if (not j or hist[j-1]['role']!='assistant' or len(calls)!=1
                or calls[0]['id']!=key or calls[0]['function']['name']!='workspace'
                or v['tool_call_id']!=key or key in seen):
            return messages,[]
        seen.add(key)
        original=receipts[key]
        args=json.loads(calls[0]['function']['arguments'])
        if (not exact(json.loads(m['content']),original)
                or not exact(issued[key],dict(tool='workspace',arguments=args))):
            return messages,[]
        for c in original.get('components',[]):
            if c['id'] in seen or not exact(receipts[c['id']],c['result']):
                return messages,[]
            seen.add(c['id'])
        if not eligible(original) or any('error' in c['result'] for c in original['components']):
            continue
        for c in original['components']:
            if c['tool']=='get_robot_snapshot' and c['result'].get('snapshot_id'):
                camera=j
            if c['result'].get('attempt_id') and c['result'].get('motion_readback'):
                motion=j
        last=j
        if j<cut:
            pairs.append((j,key,original))
    out=list(messages)
    indexed=[]
    for j,key,receipt in pairs:
        if j in (camera,motion,last):
            continue
        msg=messages[j]
        value=json.loads(msg['content'])
        if not (exact(receipt,value) or any(exact(display(key,receipt,mode=m),value)
                                          for m in ('older','receipts'))):
            continue
        body=compact(summary(key,receipt))
        if len(body)<len(msg['content']):
            out[j]=dict(msg,content=body)
            indexed.append(key)
    return out,indexed


def project(hist,messages,receipts,issued):
    try:
        return _project(hist,messages,receipts,issued)
    except (ValueError,AttributeError,KeyError,IndexError,TypeError):
        return messages,[]
