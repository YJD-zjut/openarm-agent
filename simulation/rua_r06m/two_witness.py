"""Registered developer-only diagnostic, never imported by an agent."""
import argparse
import json
import os
from pathlib import Path
import numpy as np

from .two_world import TwoWorld, SeparatedWorld


class Stop(Exception):
    pass


def require(test, message):
    if not test:
        raise Stop(message)


def inspect(policy, sim, output):
    events = dict(observations=[], calls=[], search=[])
    output['records'] = records = []
    def invoke(tool, **args):
        record = dict(tool=tool, args=dict(args), time=float(sim.d.time), op=len(sim.ops))
        records.append(record)
        response = policy.call(sim, tool, args, events)
        record.update(response=response, end=float(sim.d.time), op_after=len(sim.ops))
        print(tool, len(sim.ops), sim.d.time, response.get('status',response.get('error')), flush=True)
        require(not sim.locked and not response.get('halted') and not policy.unknown(response), 'control stop')
        return response

    for channel,x,y in [(2,.28,-.20),(0,.37,-.08)]:
        op=len(sim.ops)
        sid=invoke('get_robot_snapshot')['snapshot_id']
        # Developer selection only, from observed RGB; no simulator object IDs.
        surfaces=sim.views['d415']
        indices=[j for j,r in enumerate(surfaces) if np.argmax(r['rgb'])==channel
                 and r['rgb'][channel]>max(np.delete(r['rgb'],channel))+40]
        records[-1].update(developer_candidates=indices,surfaces=surfaces)
        require(len(indices)==1,'ambiguous visible surface')
        options=invoke('prepare_grasp_preview',snapshot_id=sid,view='d415',index=indices[0])
        require(len(options.get('options',[]))==1,'no unique preview')
        grasp=invoke('execute_grasp_attempt',preview_id=options['options'][0]['preview_id'],after_operation=op)
        require(grasp.get('status')=='completed' and len(sim.ops)==op+1 and sim.planner.payload is not None,'grasp')
        held=invoke('get_robot_snapshot')['snapshot_id']
        stale=invoke('check_placement',snapshot_id=sid,x_m=x,y_m=y)
        require(stale.get('error')=='stale_snapshot','old snapshot accepted')
        pre=invoke('check_placement',snapshot_id=held,x_m=x,y_m=y)
        require(pre.get('nominal_route_found') is True,'placement preview')
        place=invoke('place_on_support',snapshot_id=held,x_m=x,y_m=y,after_operation=op+1)
        require(place.get('status')=='completed' and len(sim.ops)==op+2,'place')
        require(sim.planner.payload is None and sim.planner.allowed is None,'residual permission')
        require(not sim.planner.support,'support flag')
        output['boundaries'].append(dict(time=float(sim.d.time),operation=len(sim.ops),
                                         payload=None,allowed=None,locked=bool(sim.locked)))


if __name__=='__main__':
    out=Path(os.environ['R04_OUTPUT'])
    parser = argparse.ArgumentParser()
    parser.add_argument('--separated', action='store_true')
    policy = (SeparatedWorld if parser.parse_args().separated else TwoWorld)(semantic_port=19152)
    cfg,api,_,budget=policy.setup()
    assert budget is None
    sim=policy.sim_class(cfg)
    data=dict(run=sim.run.name,tools=len(api),boundaries=[],role='developer',model_requests=0)
    print(sim.run,flush=True)
    try:
        policy.started(sim)
        inspect(policy,sim,data)
        data['terminal']='developer sequence ended'
    except Stop as stop:
        data['terminal']=str(stop)
    finally:
        sim.close()
        (out/'result.json').write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False))
        print('terminal',data.get('terminal','exception'),flush=True)
