"""F318. Recompute the failed wrist match and drain an immutable actor stream."""
from io import BytesIO
import json,os
from math import dist
from pathlib import Path
from threading import Event,get_ident
from types import SimpleNamespace as NS
from unittest.mock import patch
import numpy as np
from .hold_pair import source
from .area_probe import fact
from .cropped_pair import frame
from .occlusion_probe import recorded
from .occlusion import hypotheses
from .target_track import PatchTrack
from .recovery import unique_match
from .idle_clock import IdleClock
from .stream import receive


def optical(get,ops,seq):
    previous,failed=ops[:2]
    a=previous['observation_before']
    b=failed['observation_before']
    sid=failed['alignment']['snapshot_id']
    assert previous['reason']=='visual_target_changed' and failed['reason']=='wrist_visibility'
    assert not failed['visual_servo']['active'] and failed['visual_servo']['samples']==0
    assert failed['intent']['track_target'] is False and failed['alignment']['estimate']['d435'] is None
    def preview(index):
        op=ops[index]
        args,v=next((r,q) for i,n,r,q in seq if n=='prepare_grasp_preview'
                    and any(y['preview_id']==op['intent']['preview_id'] for y in q['options']))
        assert args['snapshot_id']==op['observation_before'] and args['view']=='d415'
        return args['index'],v
    j,_=preview(0)
    k,offered=preview(1)
    old,items,members=recorded(get,a)
    anchor=PatchTrack(old,a,j,items[j],members[j]).anchor
    d,observed,_=recorded(get,b)
    choices,regions=hypotheses(items[j],anchor.color_std,d,observed,k)
    wrist,_=frame(get,sid,'d435')
    assert len(choices)==offered['wrist_review']['possible_extensions']
    def last(turn):
        msgs=fact('316',f'{turn}.wire')['messages']
        r=next(json.loads(v['content']) for v in reversed(msgs) if v['role']=='tool')
        return r['components'][-1]['result']
    assert last(5)['wrist_review']==offered['wrist_review']
    evidence=last(6)['wrist_evidence']
    assert evidence['snapshot_id']==sid and not evidence['descent_started']
    def residual(v,w):
        return dict(center_mm=1000*dist(v['top'],w['top']),span_mm=1000*float(np.max(
            abs(np.sort(v['span'])-np.sort(w['span'])))),height_mm=1000*abs(v['height']-w['height']))
    pair=unique_match(choices,wrist)
    return dict(stopped=previous['attempt_id'],failed=failed['attempt_id'],prior=a,
                partial=b,wrist=sid,selected=observed[k],seen=evidence,offered=offered['wrist_review'],
                selected_tracking=False,regions=regions,wrist_views=wrist,
                direct=unique_match([observed[k]],wrist),pair=pair,
                residuals=[dict(idx=i,cropped=w['edge'],original=residual(observed[k],w),
                    alternatives=[residual(v,w) for v in choices]) for i,w in enumerate(wrist)])


def fixture_stream(get,h):
    # The sealed answer has no instructions to dispatch. A barrier holds its
    # first byte until the consumer ticks. No live credentials or simulator.
    data=get('14.sse')
    expected=fact('316','14.raw')
    assert not expected['choices'][0]['message'].get('tool_calls')
    ack=Event()
    workers=[]
    log=[]
    here=get_ident()
    def event(name,**kw):log.append(dict(event=name,**kw))
    session=NS(arm=None,event=event,service_model=h['binding']['deployment']['id'],
       used=set(),pending_cell=None,admit=lambda *a:(_ for _ in ()).throw(ValueError('inadmissible')),
       reconcile=lambda turn,calls,desc:False)
    cell=NS(actor=NS(writes={'execute_grasp_attempt'}),sim=NS(d=NS(time=0.),snap=None,locked=False),
            stream=session,owner=NS(isolated=False,busy=False),terminal=None,active=None,emit=event)
    clock=session.idle_clock=IdleClock(cell)
    def step(c,n):
        assert c is cell and get_ident()==here
        c.sim.d.time+=n*.001
        ack.set()
    def producer():
        workers.append(get_ident())
        if not ack.wait(3):raise RuntimeError('idle did not advance')
        yield from BytesIO(data)
    clock.after(1,'execute_grasp_attempt',dict(id='offline',value=dict(status='completed',
            attempt_id='fixture',stages=['lift'])))
    output=BytesIO()
    with patch('rua_r08f.idle_clock.step_idle',step):
        response=receive(session,14,producer(),output)
        clock.tick(final=True)
    assert workers and all(x!=here for x in workers)
    assert output.getvalue()==data and json.loads(response)==expected
    return dict(unmodified_bytes=len(data),events=[v['event'] for v in log],mock_ticks=log[-1]['ticks'],
                distinct_threads=True,no_actual_physics=True)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF318'
    h,p,get,ops,seq,_=source()
    print(json.dumps(dict(source=p.name,job=job.name,code=(job/'code').read_text().strip(),
            optics=optical(get,ops,seq),stream=fixture_stream(get,h),
            scope='Offline geometric association only, no descent, model call or assumed success.'),
            indent=1,allow_nan=False))
