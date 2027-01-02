"""Closed-job audit of route proposal, selected ticket, and all entry stages."""
from rua_r08m.foundation.balance import read


def audit(path):
    trials=[]
    proposals={}
    for i,r in enumerate(read(path/'candidates.json')):
        trial=r.get('entry_search')
        if not isinstance(trial,dict):
            continue
        assert r['rejected'] and r['stage']=='collision'
        key=trial.get('preview_id')
        if key:
            assert trial['status']=='ompl_exact' and len(trial['path'])>=3 and key not in proposals
            proposals[key]=(r['snapshot_id'],trial['path'])
            extra=trial.get('inspection_preview_id')
            if extra:
                assert extra not in proposals
                proposals[extra]=proposals[key]
        trials.append(dict(candidate=i,yaw_deg=r['yaw_deg'],**trial))
    stages=read(path/'stages.json')
    selected=[]
    for op in read(path/'operations.json'):
        plan=op.get('entry_route')
        if not plan:
            continue
        assert op['tool']=='execute_grasp_attempt' and plan['planner']=='RRTConnect'
        key=op['intent']['preview_id']
        sid,expected=proposals.pop(key)
        start=op['actual_before']
        assert (op['observation_before']==sid and expected==plan['path'] and
                expected[0]==start['joint_state']['position'][9:16])
        end=op['actual_after']['sim_time']
        steps=[s for s in stages if s['label']=='approach' and start['sim_time']<=s['initial_time']<end]
        assert len(steps)<len(expected)
        spans=[]
        t=start['sim_time']
        for s,q in zip(steps,expected[1:]):
            assert s['initial_time']==t and s['q_goal']==q and s['slide_goal']==.044
            timing=s.get('retiming',{}).get('source')
            t=s.get('finished_time')
            spans.append(dict(duration_ms=s['duration_ms'],clock=timing,settled=t is not None,
                              peak_tracking_rad=s.get('peak_joint_tracking_rad'),braked='braking' in s))
        aligned=op.get('alignment')
        if op['status']=='completed' or aligned:
            assert len(steps)==len(expected)-1 and all(x['settled'] and not x['braked'] for x in spans)
        if aligned:
            image=read(path/(aligned['snapshot_id']+'.json'))
            assert image['sim_time']>=t and image['snapshot_id']!=sid and image['sim_time']<=end
        selected.append(dict(preview_id=key,attempt=op['attempt_id'],segments=spans,
                        status=op['status'],reason=op.get('reason'),wrist=bool(aligned)))
    return dict(queries=trials,selected=selected)
