"""Opt-in robosuite 1.4.1 OSC mode for one paced Panda descent interval.

The simulation still calls SingleArm.control and applies its normal clipping.
Read the requests before clipping for diagnosis. Do not scale, send, store in
actor context, or use them as tactile feedback.
"""
import numpy as np


def applies(action,cmd,*,paced,pulse):
    return (paced and not pulse and action=='carry'
            and set(cmd)=={'xyz','quat','until_support'} and cmd['until_support'] is True)


def full_step(robot,step,action):
    ctrl=robot.controller
    if (ctrl.uncoupling is not True or 'run_controller' in vars(ctrl)
            or not ctrl.use_delta or np.max(np.abs(action[:3]))>.24000001):
        raise ValueError('unexpected isolated descent profile')
    low,high=map(np.asarray,robot.torque_limits)
    run=ctrl.run_controller
    ratios=[]
    def observed():
        output=run()
        ratios.append(np.where(output>=0,output/high,output/low))
        return output
    ctrl.run_controller=observed
    try:
        ctrl.uncoupling=False
        step(action)
    finally:
        ctrl.uncoupling=True
        del ctrl.run_controller
    samples=np.asarray(ratios)
    return dict(substeps=len(samples),peak_requested_ratio=float(samples.max()),
                clipped_substeps=int((samples>1).any(axis=1).sum()),
                clipped_by_joint=(samples>1).sum(axis=0).tolist())
