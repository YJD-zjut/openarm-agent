"""Necessary conditions from body geometry, never gates or suggestions.

Both the native pose solver's translation and orientation tolerance are included.
The geometry is for a fixed base, seven revolutes and the original OpenArm TCP.
"""
import math
from types import SimpleNamespace
import numpy as np
from model import axes
from plan import Planner, fk, mj
from backend import Sim
from rua_r05m.placement_preview import geometry

# Per plan.Planner.ik: weighted norm < 0.0001, orientation weight 0.16.
# Use a conservative sum bound on displacement of the distal hinge point.
def describe(g, distance):
    radius=np.linalg.norm(g['wrist_axis_point_in_tcp'])
    tolerance=.0001*(1+radius/.16)
    difference=float(g['shoulder_to_wrist_upper_bound']-distance)
    return dict(margin_mm=round(difference*1000,4),
                outside_including_solver_tolerance=bool(difference < -tolerance),
                tolerance_bound_mm=round(float(tolerance)*1000,5))


def at_pose(g, pose):
    p=pose[:3,3]+pose[:3,:3]@g['wrist_axis_point_in_tcp']
    return describe(g,np.linalg.norm(p-g['shoulder_axis_point']))


def preview_scope(g,top,insertion):
    # The native approach uses the same wrist orientation at both points.
    # For R = table_axes Rz(theta) Rx(pi), solve the minimum distance over
    # every yaw exactly. Theta is not limited to the tested patch axes.
    x,y,z=axes.T@(np.asarray(top)-g['shoulder_axis_point'])
    wx,wy,wz=g['wrist_axis_point_in_tcp']
    radius=math.hypot(x,y)
    lever=math.hypot(wx,wy)
    def point(dh):
        return describe(g,math.hypot(radius-lever,z-insertion+dh-wz))
    return dict(contact=point(0),approach=point(.081),insertion_m=insertion,
                calibration='measured patch top, simulated base / compiled arm',
                scope='Only this fixed surface-normal preview family at this measured point. '
                      'Negative margin is outside the nominal shoulder-to-wrist bound. '
                      'Nonnegative is not IK, collision, identity, payload, or grasp evidence.')


def body_at(m,q):
    d=mj.MjData(m)
    d.qpos[:18]=q
    mj.mj_forward(m,d)
    return geometry(SimpleNamespace(m=m,d=d)),fk(d)


def compatible(s):
    return (type(s).prepare_grasp_preview is Sim.prepare_grasp_preview and
            type(s.planner).ik is Planner.ik and s.m.nq>=18)
