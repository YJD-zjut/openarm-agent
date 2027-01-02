"""Retain commands in a one-writer simulation while no action is in flight.

An integration interval is not an operation, a fresh image, or a new target.
Clock policies supply the duration. The body owns every physics and guard step.
"""
from time import monotonic_ns
import numpy as np
from .steering import pose


def step_idle(cell,ticks):
    s=cell.sim
    if (cell.active or cell.owner.isolated or cell.owner.busy or cell.terminal or s.locked or
            s.m.opt.timestep!=.001 or type(ticks)!=int or ticks<=0):
        raise RuntimeError('invalid passive interval')
    u=s.d.ctrl.copy()
    before=pose(s.d)
    stage=dict(label='idle_hold',initial_time=before['sim_s'],requested_ms=ticks,
               initial_state=before,ctrl=u.tolist(),begin_ns=monotonic_ns(),after_operation=len(s.ops))
    s.stages.append(stage)
    try:
        s.step(ticks)
    except ValueError as exc:
        stage['guard']=str(exc)
        raise
    finally:
        stage.update(end_ns=monotonic_ns(),finished_time=float(s.d.time),final_state=pose(s.d),
                     locked=s.locked,command_unchanged=bool(np.array_equal(s.d.ctrl,u)))
        cell.emit('idle_interval',**stage)
    if (not stage['command_unchanged'] or len(s.ops)!=stage['after_operation'] or
            abs(stage['finished_time']-stage['initial_time']-ticks/1000)>1e-8):
        raise RuntimeError('unreconciled passive interval')
    return stage
