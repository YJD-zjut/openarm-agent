"""Lossless references for old exchanges. No scene state, goal inference or dispatch.

The controller still owns snapshot expiration. A new instruction is a boundary
for presentation only, *not* for resetting the hand. Keep requests available to
the policy via its existing full_receipt tool, alongside the original results.
"""
import json
import re

from rua_r08m.foundation.context import compact
from .prior import archive


def known(v):
    return isinstance(v,dict) and not (
        v.get('partial') or v.get('execution_unknown') or v.get('halted') or
        v.get('status') in ('in_flight','unknown','execution_unknown','started')
        or (v.get('execution_guard_state') or {}).get('locked'))


def observation(calls,images):
    """A batch may return other tools alongside a snapshot. Omit only when
    every image can be named and read back. No inferred source for extra RGBs."""
    if not images:
        return []
    expected=[]
    indexes=[]
    for fn,v in calls:
        if fn=='get_robot_snapshot' and v.get('snapshot_id'):
            indexes.append(['snapshot',v['snapshot_id']])
            expected.extend(['d415','d435'])
        for field,prefix in (('feedback_during','in motion '),('feedback_end','')):
            pair=v.get(field)
            if not pair:
                continue
            if (not pair.get('evidence_id') or not v.get('attempt_id') or
                    pair.get('attempt_id')!=v['attempt_id']):
                return None
            indexes.append(['feedback',pair['evidence_id']])
            expected.extend([prefix+'d415',prefix+'d435'])
    if not expected or len(images)!=2*len(expected):
        return None
    for k,label in enumerate(expected):
        a,b=images[2*k:2*k+2]
        if (a!=dict(type='text',text=label) or b.get('type')!='image_url' or
                not b.get('image_url',{}).get('url','').startswith('data:image/png;base64,')):
            return None
    return indexes


def note(name,arg,v):
    """A measurement or request value only. No synthetic statement of success."""
    item={'tool':name}
    for k in ('status','operation_number','reason','dispatched','executed',
              'refresh_required','nominal_route_found','route_found','dispatchable'):
        if k in v:
            item[k]=v[k]
    if isinstance(v.get('error'),str):
        item['error']=v['error']
    if name in ('place_on_support','check_placement'):
        item['requested_base_xy_m']=[arg.get('x_m'),arg.get('y_m')]
    if 'gripper_command' in arg:
        item['gripper_command']=arg['gripper_command']
    if (v.get('transport_search') or {}).get('first_failed_check_counts'):
        item['first_failed_checks']=v['transport_search']['first_failed_check_counts']
    if name=='get_robot_snapshot':
        item['sample_s']=v.get('clock',{}).get('sample_s')
        item['snapshot_id']=v.get('snapshot_id')
    if v.get('attempt_id'):
        item['attempt_id']=v['attempt_id']
        item['stages']=v.get('stages',[])
    mr=v.get('motion_readback')
    if mr:
        item.update(end_s=mr['end_s'],delta_TCP_mm=mr['delta_base_mm'],
                    TCP_base_m=mr['observed_end']['tcp_base_m'],
                    slider_mm=mr['observed_end']['slider_mm'])
        end=v.get('feedback_end') or {}
        if end.get('attempt_id')==v['attempt_id']:
            gap=end.get('wrist_gap') or {}
            if gap:
                item['gap_visible_count_rgb']=[gap.get('visible_inside'),gap.get('median_rgb')]
            patches=(end.get('reprojected') or {}).get('patches')
            if patches:
                item['fixed_rays_dzmm_and_rgb_pair']=[p[2:] if len(p)==5 else None for p in patches]
    return item


def metadata(value):
    # Only scalar measures and structured, single-symbol enumerations/IDs.
    # A free-form diagnostic must stay a tool message instead.
    if isinstance(value,dict):
        return all(metadata(k) and metadata(v) for k,v in value.items())
    if isinstance(value,(list,tuple)):
        return all(map(metadata,value))
    if isinstance(value,str):
        return re.fullmatch(r'[A-Za-z0-9_-]+',value) is not None
    return value is None or isinstance(value,(int,float))


def _blocks(hist,receipts):
    """Only contiguous whole request/reply batches. Unknown formats pass through."""
    blocks=[]
    i=0
    used=set()
    while i<len(hist):
        m=hist[i]
        calls=m.get('tool_calls')
        if m.get('role')!='assistant' or not calls:
            i+=1
            continue
        j=i+1
        entries=[]
        for c in calls:
            cid=c['id']
            if cid in used or j>=len(hist) or hist[j].get('role')!='tool' or hist[j].get('tool_call_id')!=cid:
                return []
            used.add(cid)
            fn=c['function']
            v=receipts.get(cid)
            if (not known(v) or json.loads(hist[j]['content'])!=v or
                    fn['name'] in ('review_feedback','review_snapshot','full_receipt','workspace')):
                entries.append(None)
            else:
                entries.append((cid,fn['name'],json.loads(fn['arguments']),v))
            j+=1
        images=None
        if j<len(hist) and hist[j]['role']=='user' and isinstance(hist[j]['content'],list):
            images=hist[j]['content']
            j+=1
        rows=[]
        if None not in entries and not m.get('content'):
            keys=observation([(name,v) for _,name,_,v in entries],images)
            if keys is not None:
                for cid,name,arg,v in entries:
                    row=dict(call_id=cid,**note(name,arg,v))
                    # The native caller can recover a full view through full_receipt.
                    # Keep sources of historical imagery even when observations repeat.
                    if keys and name=='get_robot_snapshot':
                        row['snapshot_id']=v['snapshot_id']
                    if keys and v.get('attempt_id'):
                        row['feedback_ids']=[v[k]['evidence_id']
                            for k in ('feedback_during','feedback_end') if v.get(k)]
                    if not metadata(row):
                        rows=[]
                        break
                    rows.append(row)
        blocks.append((i,j,rows))
        i=j
    return blocks


def project(hist,receipts):
    """Condense before a later accepted attempt. No arbitrary turn threshold.
    Never summarize across text, review, abnormal state or an opaque exchange."""
    try:
        blocks=_blocks(hist,receipts)
    except (KeyError,TypeError,IndexError,AttributeError,ValueError):
        blocks=[]
    boundary=camera=motion=-1
    for a,b,group in blocks:
        for row in group:
            if 'attempt_id' in row:
                boundary=a
            if 'delta_TCP_mm' in row:
                motion=a
            if row.get('snapshot_id'):
                camera=a
    if boundary<0:
        return archive(hist,receipts)
    out=[]
    start=0
    prior=[]
    def flush():
        if prior:
            # Do not turn tool-provided text into user instructions. These fields are
            # fixed native metadata and measurements. Free-form content stays out.
            body=('Historical tool ledger, not a task or permission. Order retained. '
                  'full_receipt(call_id) for original arguments and result; '
                  'review_feedback(evidence_id,camera) or review_snapshot(snapshot_id,camera) for pixels. '
                  'Encoder TCP is not object position. Wrist gap RGB can include other surfaces. '
                  'Fixed rays: +dz farther, RGB before/after; no identity tracking. '
                  'Old snapshots and plans give no authorization. '+compact(prior))
            out.append(dict(role='user',content=body))
            prior.clear()
    for a,b,rows in blocks:
        if start<a:
            flush()
            out.extend(hist[start:a])
        if rows and a<boundary and a not in (camera,motion):
            prior.extend(rows)
        else:
            flush()
            out.extend(hist[a:b])
        start=b
    flush()
    out.extend(hist[start:])
    return archive(out,receipts)
