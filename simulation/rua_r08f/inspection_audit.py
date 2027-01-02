"""Read-only. Match offered and used OpenArm views to real camera frames."""
import json,sys
from .area_probe import fact
from .cell_view import exact
from .cropped_pair import frame
from .gap_audit import records


def review(tag):
    h,d,get=records(tag)
    e=json.loads(get('events.json'))
    rt=list(map(json.loads,get('runtime.jsonl').splitlines()))
    raw=json.loads(get('operations.json'))
    stages=json.loads(get('stages.json'))
    assert not h['exception'] and not h['controller_isolated']
    calls=[x for x in rt if x['event']=='program_component']
    log=[(v['i'],v['id'],c['id'],c['tool'],c['result']) for v in e['calls']
         if v['schema'] and v['tool']=='workspace' for c in v['result']['components']]
    assert [(x['turn'],x['parent'],x['cid'],x['tool']) for x in calls]==[a[:4] for a in log]
    assert [r[-1]['attempt_id'] for r in log if r[-1].get('attempt_id')]==[o['attempt_id'] for o in raw]
    actor=[a['turn'] for a in h['program']['streams']]
    plans={}
    proposals=[]
    selected=[]
    motion={a['attempt']:a.get('encoder',{}).get('last_payload')
            for row in h['program']['cells'] for a in row['children'] if a['attempt']}
    for event,entry in zip(calls,log,strict=True):
        i,parent,cid,name,r=entry
        assert not r.get('execution_unknown')
        if name=='prepare_grasp_preview' and r.get('options'):
            # A preview may be consumed in the originating program itself.
            # Seeing it in the following input is then not a prior read.
            turn=next((a for a in actor if a>i),None)
            shown=[]
            if turn is not None:
                msg,=[m for m in fact(tag,str(turn)+'.wire')['messages'] if m.get('tool_call_id')==parent]
                rep=json.loads(msg['content'])
                for c in rep.get('components',[]):
                    if c['id']==cid:
                        shown=c['result'].get('options',[])
            offered=[]
            for row in r['options']:
                pid=row['preview_id']
                assert pid not in plans
                if 'inspection_for' in row:
                    other,=[z for z in r['options'] if z['preview_id']==row['inspection_for']]
                    assert (not other['extra_inspection_move'] and row['extra_inspection_move']
                            and other['yaw_deg']==row['yaw_deg'] and other['projected_border_px']<0)
                display=turn if any(exact(k,row) for k in shown) else None
                plans[pid]=(event,display,row)
                offered.append(dict(preview=pid,extra_for=row.get('inspection_for'),delivered=display,
                                    predicted_px=row.get('projected_border_px'),
                                    camera_motion=row.get('extra_inspection_move')))
            proposals.append(dict(turn=i,child=cid,query=event['args'],options=offered))
        if name!='execute_grasp_attempt' or not r.get('attempt_id'):continue
        op,=[a for a in raw if a['attempt_id']==r['attempt_id']]
        pid=op['intent']['preview_id']
        source,shown,choice=plans[pid]
        assert (op['observation_before']==source['args']['snapshot_id']
                and pid==event['args']['preview_id'])
        t0,t1=[op[k]['sim_time'] for k in ('actual_before','actual_after')]
        parts=[s for s in stages if t0<=s['initial_time']<t1]
        assert [x['label'] for x in parts]==op['stages']
        x=dict(turn=i,operation=op['operation_number'],attempt=op['attempt_id'],selected=choice,
               prepared=source['turn'],on_wire_before_selection=shown is not None and shown<=i,
               status=op['status'],reason=op.get('reason'),stages=op['stages'],
               inspection_intervals_s=[[s['initial_time'],s.get('finished_time')]
                                       for s in parts if s['label']=='inspect'])
        if op.get('alignment'):
            align=op['alignment']
            image=align['snapshot_id']
            observed,_=frame(get,image)
            match=align['estimate'].get('d435')
            if match:
                assert any(exact(w,match) for w in observed)
            x['wrist']=dict(snapshot=image,matched=match,patches=len(observed))
        selected.append(x)
    return dict(run=d.name,offered=proposals,used=selected,through_last_payload=motion,
                scope='Measured wrist patches, explicit previews and delivered choices. '
                'Sensor movement or option availability alone does not establish necessity.')


if __name__=='__main__':
    assert __debug__
    print(json.dumps(review(sys.argv[1]),indent=1,allow_nan=False))
