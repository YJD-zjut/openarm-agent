"""Offline control: verify actual snapshots, extra exposures, retrieval and protected motion."""
from pathlib import Path
import json
import os
import sys

from backend import put
from .controls import main,load
from .indicator import Fixture
from .pilot import Pilot
from .profile import configure
from .retime import load as compile_profile
from .signals import recall
from .context import highlights
from .indicator_check import images


def verify(path,case):
    t=load(path/'events.json')
    call=t['calls'][1]
    r=call['result']
    seq=r['sequence']
    raw=seq['samples']
    assert seq['anchor_snapshot']==t['calls'][0]['result']['snapshot_id']
    assert raw[0][1]==r['feedback_during']['evidence_id']
    assert len(raw)==len({v[1] for v in raw})>1
    logs=[json.loads(x) for x in (path/'runtime.jsonl').read_text().splitlines()]
    frames=[x for x in logs if x['event'] in ('early_exposure','stream_exposure')]
    assert [x['public']['evidence_id'] for x in frames]==[x[1] for x in raw]
    for n,((at,sid,patch),log) in enumerate(zip(raw,frames,strict=True)):
        assert log['public']['attempt_id']==r['attempt_id']
        assert log['public']['reprojected']['patches']==patch
        assert abs(at-(r['motion_readback']['start_s']+(n+1)*seq['period_requested_sim_s']))<1e-6
        assert recall(path,sid,'d415')['sim_s']==at
        if n:
            try:
                recall(path,sid,'d435')
            except ValueError:
                pass
            else:
                raise AssertionError('published a missing wrist image')
    assert 0<=r['motion_readback']['end_s']-raw[-1][0]<seq['period_requested_sim_s']+1e-6
    if t['termination']=='stop':
        q=load(path/'3.request.json')
        msg=next(x for x in q['messages'] if x.get('tool_call_id')==call['id'])
        wire=json.loads(msg['content'])
        assert wire['sequence']==highlights(seq)
        assert wire['full_receipt']==call['id'] and wire['from_origin']==r['from_origin']
        assert images(load(path/'2.request.json'))==images(q)[-4:-2]
        assert wire['execution_guard_state']['locked']==r['execution_guard_state']['locked']
        assert wire['status']==r['status'] and wire['attempt_id']==r['attempt_id']
    if case!='encoder':
        ev=[json.loads(x) for x in (path/'indicator.jsonl').read_text().splitlines()]
        assert len(ev)==2 and ev[0]['sim_s']<raw[0][0]<ev[1]['sim_s']<raw[-1][0]
    output=dict(case=case,run=path.name,termination=t['termination'],samples=raw,
        origin=r['from_origin'],peak=highlights(seq),matched_rows=155,
        decision='synthetic, never a model',timestamps='sim seconds')
    put(Path(os.environ['R04_OUTPUT'])/'stream.json',output)
    print(path.name,len(raw),raw[0],flush=True)


def run(a,b,case,mode):
    if case=='encoder':
        compile_profile()
        cls=configure(Pilot,observations='stream',lowering='encoder-ruckig',history='compact')
        assert not any(c.__name__=='ContactClock' for c in cls.sim_class.__mro__)
    else:
        cls=configure(Fixture,observations='stream',history='compact')
    verify(main(a,b,mode,fixture=cls,case=case),case)


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]),*sys.argv[3:])
