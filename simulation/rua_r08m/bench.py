"""Paired developer controls in fresh isolated OpenArm worlds. No inference."""
import json
import os
from pathlib import Path
import sys
import time
from jsonschema import validate
from backend import put
from .episode import Layout
from .effects import effects
from .support import SupportBody, ContactClock
from rua_r05m.session_binding import fingerprint


def condition(case, body, factory=Layout):
    policy = factory(task='isolated developer control', semantic_port=0)
    cfg, api, _, _ = policy.setup()
    params = {
        'rectangle': ([-.008, -.121, -.10, 'yellow'], [.078,.049,.052], [.225, -.105]),
        'shift': ([-.009, -.127, -.16, 'yellow'], [.078,.049,.052], [.221, -.108]),
        'paired': ([-.009, -.127, -.16, 'yellow'], [.078,.049,.052], [.225, -.106]),
        'short': ([-.023, -.132, .06, 'yellow'], [.05]*3, [.292, -.050]),
    }
    obj, size, xy = params[case]
    cfg['objects'][0] = obj
    cfg['shapes09'][0][1] = size
    if case == 'shift':
        cfg['objects'][1] = [.053, .078, -.09, 'blue']
    if case == 'paired':
        cfg['objects'][1] = [.034, .084, .32, 'blue']
    cfg['case'] = 'R08-contact-control-' + case
    policy.digest = fingerprint(cfg)
    sim=body(cfg)
    path=Path(os.environ['R04_OUTPUT'])/(case+'-'+(body.__name__ if factory is Layout else factory.__name__))
    path.mkdir()
    print(case, body.__name__, sim.run.name, flush=True)
    ev=dict(calls=[], observations=[], search=[])
    policy.started(sim)
    put(path/'registration.json',dict(run=sim.run.name,actor='developer',cfg=cfg,xy=xy,
                                    schema=fingerprint(api), policy_inference=False))
    def call(name, **args):
        tools=policy.tools_for(sim,api)
        policy.validate_arguments(sim,name,args,tools)
        schema,=[t['function']['parameters'] for t in tools if t['function']['name']==name]
        validate(args,schema)
        when=time.monotonic_ns()
        try:
            value=policy.call(sim,name,args,ev)
        except ValueError as err:
            if name!='prepare_grasp_preview' or str(err)!='candidate_search_exhausted':
                raise
            value=dict(error=str(err))
        ev['calls'].append(dict(tool=name,args=args,reply=value,start_ns=when,
                                end_ns=time.monotonic_ns(),sim_s=float(sim.d.time)))
        return value
    try:
        snap=call('get_robot_snapshot')
        targets=[i for i,v in enumerate(snap['surfaces']['d415']) if v['rgb'][2]<min(v['rgb'][:2])]
        if len(targets)!=1:
            return 'no_unambiguous_surface'
        cue=call('prepare_grasp_preview',snapshot_id=snap['snapshot_id'],view='d415',index=targets[0])
        if case in ('shift','paired') and cue.get('error')=='candidate_search_exhausted':
            # New seeds at the same measured surface; no segmentation or re-dispatch.
            assert not sim.ops and not sim.locked
            cue=call('prepare_grasp_preview',snapshot_id=snap['snapshot_id'],view='d415',index=targets[0])
        if not cue.get('options'):
            return 'no_preview'
        held=call('execute_grasp_attempt',preview_id=cue['options'][0]['preview_id'],after_operation=0)
        if sim.locked or held.get('status')!='completed' or not sim.planner.payload:
            return 'no_carriage'
        snap=call('get_robot_snapshot')
        end=call('place_on_support',snapshot_id=snap['snapshot_id'],x_m=xy[0],y_m=xy[1],after_operation=1)
        if case=='paired' and not sim.locked and end.get('status')=='completed':
            call('get_robot_snapshot')  # developer comparison of release, identical in all three
        return end.get('status')
    finally:
        put(path/'calls.json',ev)
        sim.close()
        put(path/'effects.json',effects(sim.run))


if __name__=='__main__':
    case=sys.argv[1]
    bodies = {'pair':[Layout.sim_class,SupportBody], 'phase':[ContactClock]}
    for body in bodies[sys.argv[2] if len(sys.argv)>2 else 'pair']:
        print('terminal',condition(case, body),flush=True)
