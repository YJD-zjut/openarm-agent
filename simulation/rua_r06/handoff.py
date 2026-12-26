"""D007 only: measured maintenance after monitored revocation, no extra authority."""
from pathlib import Path
from rua_r06.reconcile import check


def handover(s, prior, state):
    return (not s.unknown and not s.readonly and not s.log.inflight and not s.diagnostic
            and state.get('locked') is False and state.get('status')=='confirmed'
            and state.get('contact_checks')==dict(empty=False,supported=False,opposed_recent=True)
            and prior.get('status')=='partial' and prior.get('reason')=='visual_revocation'
            and prior.get('steps')==state.get('steps')==110
            and prior['monitor']['end']==110 and prior['monitor']['execution']==prior['execution']
            and bool(prior['monitor']['brake']))


def pause(s,r):
    from rua_r06.monitor_witness import choose
    state=s.current()
    check(handover(s,r,state),'no confirmed brake handover')
    trace=Path('evaluation/trace.jsonl')
    base=Path('runs/dcc2a4443f7841288a73a2195737b846')
    check((s.arm.run/trace).read_bytes().splitlines()==(base/trace).read_bytes().splitlines()[:110],
          'D002 prefix')
    check(s.actor('fresh','observe',{})['status']=='read','read')
    pixel=choose(s.arm.data['agentview'],'yellow')
    selection=s.actor('new-watch','monitor_next_move',dict(snapshot_id=s.snapshot['snapshot_id'],pixel=pixel))
    check(selection['status']=='read','new monitor')
    held=s.actor('maintenance','maintain_pose',dict(reference='current_state',steps=10))
    now=s.current()
    s.event('maintenance_outcome',result=held,current=now)
    check(held['status']=='motion_completed' and not s.unknown and not s.log.inflight and
          not now['locked'] and now['status']=='confirmed' and now['steps']==120 and
          now['contact_checks']==state['contact_checks'],'hold boundary')
    stale=s.actor('stale','move',dict(frame='world',xyz_m=state['eef'],orientation=dict(quat_xyzw=state['quat'])))
    check(stale['status']=='not_started' and stale['dispatched'] is False and
          stale['reason'].startswith('monitor source changed') and s.current()['steps']==120,'stale')
    check(s.actor('after-hold','read_body_state',{})['status']=='read','fresh read')
