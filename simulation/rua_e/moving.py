"""Non-dispatching Panda adapter for the published R02 Clock in-flight frame."""
import hashlib
import io
import json
from pathlib import Path

import numpy as np

from rua_perception.observation import Identity, Observation
from rua_perception.state import SelfWorld

CAMERAS=('agentview','robot0_eye_in_hand')


def frame(memory, session, raw, ticks):
    """Only caller-supplied publication data, no trace, score, future state or command."""
    if not isinstance(session,str) or not session:
        raise ValueError('session')
    digest=hashlib.sha256(raw).hexdigest()
    with np.load(io.BytesIO(raw),allow_pickle=False) as z:
        n=int(z['step'])
        t=float(z['time'])
        capture=int(z['capture_ns'])
        def one(kind,k):
            rows=[r for r in ticks if r['kind']==kind and r['step']==k]
            if len(rows)!=1:
                raise ValueError('missing or ambiguous clock record')
            return rows[0]
        prior=one('sample',n-1)
        at=one('sample',n)
        published=one('publish',n)
        if not (prior['ns']<capture<=at['ns']<=published['ns'] and
                prior['sim']<t==at['sim']==published['sim']):
            raise ValueError('clock ordering')
        dt=t-prior['sim']
        if not (np.array_equal(z['eef'],at['eef']) and np.array_equal(z['jaw'],at['jaw'])
                and np.allclose(z['velocity'],(z['eef']-prior['eef'])/dt,rtol=0,atol=1e-10)):
            raise ValueError('sample mismatch')
        sid=f'{session}/tap/{n}/{capture}'
        state=dict(state_id=sid,body_id='Panda',frame='world',time_s=t,tcp_m=z['eef'].tolist(),
                   finger_slides_m=z['jaw'].tolist(),velocity_m_s=z['velocity'].tolist(),
                   velocity_interval_s=dt,velocity_source='backward difference, sampled EEF',
                   tool_body_quat_xyzw=z['quat'].tolist(),capture_ns=capture,
                   published_ns=published['ns'],packet_sha256=digest)
        views={}
        for cam in CAMERAS:
            i=Identity(sid,sid,cam,t,'world','r02_clock.reported')
            views[cam]=Observation(i,z[cam],z[cam+'_z'],z[cam+'_K'],z[cam+'_T'],state)
    memory.record_body(state)
    for obs in views.values():
        memory.attach(obs)
    return dict(snapshot_id=sid,state=state,holding=None,support=None,
                limitation='reported clock; render and EEF substep alignment unproven'),views


def review(p):
    from PIL import Image
    import base64
    ticks=list(map(json.loads,(p/'clock.jsonl').open()))
    raw=(p/'tap.npz').read_bytes()
    memory=SelfWorld()
    rec,views=frame(memory,p.name,raw,ticks)
    b=rec['state']
    wire=(p/'1.wire').read_bytes()
    if (p/'candidate-1.json').exists():
        meta=json.loads((p/'candidate-1.json').read_bytes())
    else:
        ledger=next(p.glob('?'*32+'.jsonl'))
        meta,=[r for r in map(json.loads,ledger.open()) if r['kind']=='inflight_candidate']
    assert hashlib.sha256(wire).hexdigest()==meta['wire']
    assert meta['captured']==b['capture_ns'] and meta['received']>=b['capture_ns']
    content=json.loads(wire)['messages'][-1]['content']
    data=json.loads(content[0]['text'])
    for key,k in [('time','time_s'),('eef','tcp_m'),('velocity','velocity_m_s'),
                  ('jaw','finger_slides_m'),('quat','tool_body_quat_xyzw')]:
        assert data[key]==b[k]
    for part,cam in zip(content[1:],CAMERAS,strict=True):
        image=base64.b64decode(part['image_url']['url'].split(',',1)[1],validate=True)
        assert np.array_equal(np.asarray(Image.open(io.BytesIO(image))),views[cam].rgb)
    # Mutations on local values only, never change the original record.
    step=int(np.load(io.BytesIO(raw))['step'])
    j=next(j for j,r in enumerate(ticks) if r['kind']=='sample' and r['step']==step)
    tests=[ticks[:j]+ticks[j+1:],ticks+[ticks[j]]]
    for change in [dict(ns=b['capture_ns']-1),dict(eef=[0,0,0]),dict(sim=b['time_s']+.001)]:
        tests.append(ticks[:j]+[{**ticks[j],**change}]+ticks[j+1:])
    for test in tests:
        try:
            frame(SelfWorld(),p.name,raw,test)
        except ValueError:
            continue
        raise AssertionError('accepted corrupted pair')
    return dict(**rec,wire=meta['wire'],negative_controls=len(tests),
                ticks_during_request=sum(r['kind']=='input' and meta['send_ns']<=r['ns']<=meta['response_ns'] for r in ticks))

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    base=Path(__file__).resolve().parents[1]/'r02_h_review'
    print(json.dumps([review(p.parent) for p in sorted(base.glob('*/tap.npz'))],indent=2))
