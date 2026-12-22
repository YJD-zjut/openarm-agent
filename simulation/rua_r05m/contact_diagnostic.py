"""New isolated developer diagnostic; original A03 is never modified/replayed."""
import json
import os
import sys
from pathlib import Path

from backend import put
from rua_r05m.new_task import NewTask
from rua_r05m.alignment import CartesianAlignment, CartesianDescent, LocalAlignmentIK


class Trace(NewTask.sim_class):
    def step(self, n):
        try:
            return super().step(n)
        except ValueError as exc:
            planner = getattr(self, 'planner', None)
            put(self.run / 'permission-at-stop.json', dict(
                reason=str(exc), sim_s=float(self.d.time),
                allowed=getattr(planner, 'allowed', None),
                payload_exists=bool(getattr(planner, 'payload', None)),
                active=None if not getattr(self, 'active', None) else dict(
                    owner=self.active[0],
                    center=None if self.active[1] is None else self.active[1].tolist()),
                stage=self.stages[-1]['label'] if self.stages else None,
                contacts=self.contacts(),
                meaning='Observed original exception, re-raised without changing protection.'
            ))
            raise


class SplitTrace(CartesianAlignment, Trace):
    pass


class CartesianTrace(CartesianAlignment, CartesianDescent, Trace):
    pass


class LocalTrace(LocalAlignmentIK,Trace):
    pass


def main():
    if sys.argv[1:] not in ([], ['split'], ['cartesian'], ['local']):
        raise ValueError('diagnostic variant')
    policy = NewTask('R05N02')
    cfg, api, _, _ = policy.setup()
    cls = {'split':SplitTrace,'cartesian':CartesianTrace,'local':LocalTrace}.get(
        sys.argv[1] if sys.argv[1:] else None,Trace)
    sim = cls(cfg)
    print('developer-contact-diagnostic', sim.run.name, flush=True)
    policy.started(sim)
    evidence = dict(calls=[], observations=[], search=[])
    calls = []

    def call(name, **args):
        policy.validate_arguments(sim, name, args, policy.tools_for(sim, api))
        result = policy.call(sim, name, args, evidence)
        calls.append(dict(tool=name, args=args, result=result))
        return result

    try:
        sid = call('get_robot_snapshot')['snapshot_id']
        call('get_robot_state')
        # Explicit developer-selected diagnostic fixture, not autonomous success.
        index = 1
        rgb = sim.views['d415'][index]['rgb']
        if rgb[1] <= max(rgb[0], rgb[2]):
            raise ValueError('registered visible green fixture differs')
        call('measure_grasp_axes', snapshot_id=sid, camera='d415', index=index,
             closing_base=[0., 1., 0.], depth_below_top_m=.02)
        preview = call('prepare_grasp_preview', snapshot_id=sid, view='d415', index=index,
                       destination=[.34182585223964296, -.11887475297069836])
        result = call('execute_grasp_attempt', preview_id=preview['options'][0]['preview_id'],
                      after_operation=0)
        summary = dict(run=sim.run.name, actor='developer', result=result,
                       original_run='debfa289acd64f1c992107726b23c80b',
                       changed_path=bool(sys.argv[1:]), changed_permission=False,
                       changed_gains=False, model_calls=0)
        Path(os.environ['R04_OUTPUT'], 'result.json').write_text(json.dumps(summary, indent=2))
    finally:
        put(sim.run / 'diagnostic-calls.json', calls)
        sim.close()


if __name__ == '__main__':
    main()
