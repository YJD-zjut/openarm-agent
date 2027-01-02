"""Lossless backing store lives in Native.receipts. Project past epochs only.

No simulator access, answer, task or limit. Interprets only public values.
Every original command and every current message, task and picture survives
the existing compact view. A recall never regains motion permissions.
"""
import json

from rua_r08m.foundation.context import scan, compact


def concise(r, cid):
    keep=('snapshot_id','operation_number','attempt_id','status','reason','error',
          'executed','dispatched','partial','halted','refresh_required','validation_stage',
          'execution_unknown','sim_s','measured_slider_m','tcp_position_base_m',
          'route_found','nominal_route_found','solution_found','dispatchable',
          'current_camera_snapshot_id','after_operation','plan_id','scene_changes','surface_span')
    v={k:r[k] for k in keep if k in r}
    v.update(historical=True,full_receipt=cid)
    if r.get('clock'):
        v['sample_s']=r['clock'].get('sample_s')
    if 'source' in r and isinstance(r['source'],dict):
        v['source']={k:r['source'][k] for k in ('snapshot_id','camera','sim_s') if k in r['source']}
    for k in ('feedback_during','feedback_end'):
        if r.get(k):
            v[k]={key:r[k][key] for key in ('sim_s','evidence_id')}
    if 'motion_readback' in r:
        m=r['motion_readback']
        v['motion_readback']={k:m[k] for k in ('start_s','end_s','start_slider_mm','delta_base_mm')}
        v['motion_readback'].update({k:m['observed_end'][k] for k in ('tcp_base_m','slider_mm')})
    if 'transport_search' in r:
        a=r['transport_search']
        v['transport_search']={k:a[k] for k in ('attempted_yaws','first_failed_check_counts','global_feasibility') if k in a}
    if 'options' in r and isinstance(r['options'],list):
        v['preview_ids']=[x['preview_id'] for x in r['options'] if isinstance(x,dict) and 'preview_id' in x]
    return v


def archive(hist, receipts, *, keep_series=False):
    msgs=scan(hist,receipts)
    calls={}
    batches={}
    last=-1
    epoch=-1
    snapshot=-1
    motion=-1
    for j,m in enumerate(msgs):
        if m['role']=='assistant':
            for a in m.get('tool_calls') or []:
                calls[a['id']]=a['function']['name']
                batches[a['id']]=j
                last=j
        if m['role']!='tool':
            continue
        key=m['tool_call_id']
        v=receipts.get(key)
        if not v or key not in calls:
            continue
        if calls[key]=='get_robot_snapshot' and v.get('snapshot_id'):
            snapshot=j
        if v.get('attempt_id') and 'operation_number' in v:
            epoch=j
            if v.get('motion_readback'):
                motion=j
    for j,m in enumerate(msgs):
        if m['role']!='tool' or j>=epoch:
            continue
        cid=m['tool_call_id']
        if cid not in receipts or batches.get(cid,last)==last or j in (snapshot,motion):
            continue
        if calls[cid] in ('review_feedback','review_snapshot','full_receipt'):
            continue
        v=receipts[cid]
        if (v.get('halted') or v.get('partial') or v.get('execution_unknown')
                or v.get('status') in ('unknown','execution_unknown','in_flight')
                or v.get('execution_guard_state',{}).get('locked')):
            continue
        shortened=concise(v,cid)
        if keep_series and v.get('motion_readback') and v.get('sequence'):
            # Use exactly the public projection that the original turn received.
            # No draft, hidden contact, truth, event classifier or preferred frame.
            prior=json.loads(m['content'])
            if prior.get('attempt_id')==v.get('attempt_id') and 'sequence' in prior:
                shortened['sequence']=prior['sequence']
        view=compact(shortened)
        if len(view)<len(m['content']):
            msgs[j]=dict(m,content=view)
    return msgs
