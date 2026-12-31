"""Developer reference controls for an opt-in motion evidence variant."""
import json
from pathlib import Path
import os
import sys
import numpy as np

from .observed_motion import Predicted, Paced, forecast


def test(root):
    current=Predicted(task='registration',semantic_port=0)
    prior=Paced(task='registration',semantic_port=0)
    args=current.setup()
    assert args==prior.setup() and current.system==prior.system
    assert current.writes==prior.writes and current.sim_class is prior.sim_class
    cfg,api,_,_=args
    sim=current.sim_class(cfg)
    current.started(sim)
    events=dict(calls=[],observations=[],search=[])
    out=dict(run=sim.run.name,matched_prior=True,tools=len(api),actor='developer',checks=[])
    try:
        snap=current.call(sim,'get_robot_snapshot',{},events)
        def state():
            return (sim.d.time,sim.d.qpos.tobytes(),sim.d.qvel.tobytes(),sim.d.ctrl.tobytes(),
                    len(sim.ops),len(sim.stages),sim.snap,sim.locked,repr(sim.search_rng.bit_generator.state))
        msg=json.loads((root/'8.response.json').read_bytes())['choices'][0]['message']
        probe=json.loads(msg['tool_calls'][0]['function']['arguments'])
        sid=probe['snapshot_id']
        for camera in sim.frames:
            assert np.array_equal(sim.frames[camera][1],np.load(root/(sid+camera+'.npy'),allow_pickle=False))
        probe['snapshot_id']=snap['snapshot_id']
        start=state()
        for key,a in [('same',probe),('away',dict(probe,translation_m=[0.,0.,.02])),
                      ('stale',dict(probe,snapshot_id=sid)),
                      ('unreachable',dict(probe,translation_m=[0.,0.,3.]))]:
            before=prior.call(sim,'check_motion',a,events)
            after=current.call(sim,'check_motion',a,events)
            extra=after.pop('unloaded_palm_prediction',None)
            assert before==after and state()==start
            if key=='same':
                assert extra and 'unavailable' not in extra
                assert np.allclose(extra['joint_target_rad'],json.loads((root/'stages.json').read_bytes())[0]['q_goal'])
            if key=='stale':
                assert extra is None or extra.get('detail')=='stale_snapshot'
            out['checks'].append(dict(variant=key,feasible=before.get('feasible'),
                  error=before.get('error'),prediction=extra,unchanged=True))
        forged=dict(probe,snapshot_id=sid)
        try: forecast(sim,forged,{})
        except ValueError as exc: assert str(exc)=='stale_snapshot'
        else: raise AssertionError('substituted identity')
        out['preserved_native_state']=state()==start
    finally:
        sim.close()
        Path(os.environ['R04_OUTPUT'],'control.json').write_text(json.dumps(out,indent=2,allow_nan=False))
    print(out['run'],[(x['variant'],x['feasible'],x['error']) for x in out['checks']])


if __name__=='__main__':
    test(Path(sys.argv[1]))
