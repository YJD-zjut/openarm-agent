"""F283. A read-only view of probes and the SAME public RGB-D snapshot.

Use existing OpenCV geometry, calibrated table and caller's query order.
The API, notebook values and individually addressable receipts stay intact.
No scene handle, new placement checks, policy, selection, or permissions.
"""
import json
import math
import cv2
import numpy as np
from model import table,axes,half
from .cell_view import compact,display,eligible,exact


def polygon(surface):
    # general09.patches: fitted yaw is in the table plane, not camera pixels.
    uv=((np.asarray(surface['top'])-table)@axes)[:2]
    wh=surface['span']
    if len(wh)!=2 or min(wh)<=0 or not np.isfinite([*uv,*wh,surface['yaw']]).all():
        raise ValueError('invalid visible extent')
    return cv2.boxPoints((tuple(uv),tuple(wh),math.degrees(surface['yaw'])))


def distance_mm(xy,contours):
    if not contours:
        return None
    xy=np.asarray(xy,dtype=float)
    center=table+axes[:,2]*half[2]
    z=center[2]-axes[:2,2]@(xy-center[:2])/axes[2,2]
    local=tuple(((np.r_[xy,z]-table)@axes)[:2])
    return [round(-1000*cv2.pointPolygonTest(c,local,True),1) for c in contours]


def view(v,snap,cid,*,offsets=False,row_errors=False):
    if (not snap.get('snapshot_id') or v['executed'] is not False or v['dispatch_authorization'] is not None
            or not exact(v['snapshot_id'],snap['snapshot_id'])
            or not exact(v['operation_number'],snap['operation_number']) or not v['rows']):
        raise ValueError('unbound query')
    # space.probe returns errors as values, one per request. A legitimate
    # read-only failure has no geometry to condense. Keep the ENTIRE query
    # verbatim, including mixed results. Binding checks above still apply.
    if row_errors and any('error' in row for row in v['rows']):
        if all((set(row) in ({'request','error'},{'request','base_xy_m','error'})
                and isinstance(row['error'],str)) if 'error' in row else
                set(row)=={'request','base_xy_m','nominal_clear','table_center_margins_m',
                           'checks','relative_geometry'} for row in v['rows']):
            return v
        raise ValueError('unrecognized error packet')
    labels=[]
    polys=[]
    for camera,patches in snap['surfaces'].items():
        for i,p in enumerate(patches):
            polys.append(polygon(p))
            labels.append([camera,i,round(1000*p['height'],1)])
    src=dict(camera_index0_height_mm=labels,visible='unknown' if not labels else
        'XY center to each visible top rectangle in order, mm. Negative inside. Includes possible '
        'held surfaces. Occlusion, footprint, hand and future access unresolved.')
    rows=[]
    checks=[]
    common=None
    for row in v['rows']:
        if set(row)!={'request','base_xy_m','nominal_clear','table_center_margins_m',
                      'checks','relative_geometry'}:
            raise ValueError('unrecognized probe row')
        geom=row['relative_geometry']
        meta={k:geom[k] for k in ('shoulder_base_xy_m','scope')}
        if common is None:
            common=meta
        elif not exact(meta,common):
            raise ValueError('inconsistent shoulder parameters')
        xy=row['base_xy_m']
        request=row['request']
        point=[request['x_m'],request['y_m']]
        extra={}
        if request['frame']=='base_offset' and offsets:
            if not exact((np.asarray(v['base_tcp_m'][:2])+point).tolist(),xy):
                raise ValueError('inconsistent TCP-relative measurement')
            extra['requested_base_offset_m']=point
        elif request['frame']!='base_xy' or point!=xy:
            raise ValueError('retain full relative requests')
        # Deduplicate the original full failure (including named pair and
        # signed distance) across yaw trials. Preserve every yaw and its order.
        trials=[]
        for original in row['checks']:
            step=dict(original)
            yaw=step.pop('yaw_delta_deg')
            if step not in checks:
                checks.append(step)
            trials.append([yaw,checks.index(step)])
        if not trials or row['nominal_clear'] is not any(c['result']=='nominal_clear' for c in row['checks']):
            raise ValueError('inconsistent probe')
        bands=[geom[k] for k in ('carry','lower')]
        rows.append(dict(base_xy_m=xy,nominal_clear=row['nominal_clear'],
            edge_xy_mm=[round(1000*x,1) for x in row['table_center_margins_m']],
            visible_mm=distance_mm(xy,polys),carry_lower_margin_mm=[a['margin_mm'] for a in bands],
            outside_with_tolerance=[a['outside_including_solver_tolerance'] for a in bands],
            yaw_deg_check_index0=trials,**extra))
    data=dict(v,full_receipt=cid,probe_view='Summary only. Native saved values unchanged.',
              rows=rows,visible_source=src,checks=checks,reach=common)
    sample=v.get('body_only_samples',{})
    if polys and 'base_xy_m_and_nearest_edge_mm' in sample:
        data['body_only_samples']=dict(sample,visible_mm_in_sample_order=[
            distance_mm(xy[:2],polys) for xy in sample['base_xy_m_and_nearest_edge_mm']])
    return data


def _project(hist,messages,receipts,issued,run,measured,rolling,linked,row_errors=False,verified=None):
    if len(hist)!=len(messages):return messages,[]
    seen=set()
    previous=None
    out=list(messages)
    changed=[]
    bound=[]
    for i,(m,wire) in enumerate(zip(hist,messages,strict=True)):
        if m['role']!=wire['role']:
            return messages,[]
        if m['role']!='tool':
            continue
        key=m['tool_call_id']
        calls=hist[i-1].get('tool_calls') or []
        if (not i or hist[i-1]['role']!='assistant' or len(calls)!=1 or calls[0]['id']!=key
                or messages[i-1]!=hist[i-1] or calls[0]['function']['name']!='workspace'
                or wire['tool_call_id']!=key or key in seen):
            return messages,[]
        seen.add(key)
        v=receipts[key]
        args=json.loads(calls[0]['function']['arguments'])
        if not exact(v,json.loads(m['content'])) or not exact(issued[key],dict(tool='workspace',arguments=args)):
            return messages,[]
        for c in v.get('components',[]):
            if c['id'] in seen or not exact(receipts[c['id']],c['result']):
                return messages,[]
            seen.add(c['id'])
        bound.append((i,key,v))
        if not eligible(v):
            previous=None
            continue
        packet=json.loads(wire['content'])
        # Preserve pre-existing aliases and archives. Only transform a full,
        # authentic result, never a snippet, a recall or a model-authored copy.
        candidates={}
        for j,c in enumerate(v['components']):
            r=c['result']
            if r.get('attempt_id') or r.get('refresh_required'):
                previous=None
            if c['tool']=='get_robot_snapshot':
                previous=r
            if c['tool']=='placement_probes' and previous and r.get('rows'):
                candidates[j]=previous
        if not candidates or not (exact(packet,v) or exact(packet,display(key,v,mode='receipts'))):
            continue
        if any(c['tool'] not in ('placement_probes','get_robot_snapshot') for c in v['components']):
            continue
        for j,snap in candidates.items():
            c=packet['components'][j]
            if not exact(c['result'],receipts[c['id']]):
                continue
            replacement=view(c['result'],snap,c['id'],offsets=bool(run),row_errors=row_errors)
            if len(compact(replacement))<len(compact(c['result'])):
                c['result']=replacement
        text=compact(packet)
        if len(text)<len(wire['content']) and not exact(packet,json.loads(wire['content'])):
            out[i]=dict(wire,content=text)
            changed.append(key)
    if run:
        from .event_window import replace
        changed.extend(replace(run,bound,out))
        if measured or rolling:
            from .event_window import retire
            retire(run,bound,out,changed)
        if rolling:
            from .rolling_window import roll
            roll(run,bound,out,changed,linked=linked)
    if verified is not None:verified.extend(bound)
    return out,changed


def project(hist,messages,receipts,issued,*,run=None,measured=False,rolling=False,linked=False,row_errors=False,verified=None):
    try:
        return _project(hist,messages,receipts,issued,run,measured,rolling,linked,row_errors,verified)
    except (ArithmeticError,ValueError,TypeError,KeyError,AttributeError,IndexError,cv2.error):
        return messages,[]
