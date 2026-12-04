#!/usr/bin/env python3
"""Offline gravity screening of restore candidates; no ROS/CAN or executable plans."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / "src"))
from calibration.homing_hardware import make_gravity_chain

CAPS = np.array([8.,6.,3.5,3.5,2.,1.5,1.5])


def dense_segments(waypoints, step=.01):
    values = np.asarray(waypoints,float)
    if values.ndim != 2 or values.shape[1] != 7 or len(values) < 2 or not np.isfinite(values).all():
        raise ValueError("Expected finite seven-joint waypoints")
    if not np.isfinite(step) or step <= 0:
        raise ValueError("Invalid sample step")
    out = [values[0]]
    for a,b in zip(values,values[1:]):
        n = max(1,int(np.ceil(max(abs(b-a))/step)))
        out.extend(a+(b-a)*t/n for t in range(1,n+1))
    return np.array(out)


def load_summary(torques, caps=CAPS):
    values = np.asarray(torques,float)
    caps = np.asarray(caps,float)
    if values.ndim != 2 or values.shape[1] != 7 or not np.isfinite(values).all() or caps.shape != (7,) or not np.isfinite(caps).all() or min(caps) <= 0:
        raise ValueError("Invalid gravity samples/caps")
    ratios = abs(values)/caps
    return {"maximum_absolute_nm":abs(values).max(0).tolist(),
            "peak_normalized_gravity":float(ratios.max()),
            "over_cap_sample_fraction":float(np.mean(np.any(ratios > 1,axis=1))),
            "gravity_screen_passed":bool(np.all(ratios <= 1)),
            "start_nm":values[0].tolist(),"end_nm":values[-1].tolist()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--redundant-endpoint",action="store_true",
                        help="Offline alternative joint solution for the same observed TCP pose")
    args = parser.parse_args()
    import PyKDL as kdl
    from controllers.serial_chain_kinematics import SerialChainKinematics
    urdf = ROOT / "generated/v10_bimanual_stock_d435_gravity_candidate.urdf"
    kin = SerialChainKinematics.from_urdf_file(urdf,"right")
    chain = make_gravity_chain(urdf)
    solver = kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81))
    def gravity(values):
        q,g = kdl.JntArray(7),kdl.JntArray(7)
        for i,v in enumerate(values): q[i] = float(v)
        if solver.JntToGravity(q,g) < 0: raise RuntimeError("KDL gravity failed")
        return np.array([g[i] for i in range(7)])
    old_dir = ROOT / "logs/20261020_mit_output_restore_plan_02"
    old_lift = json.loads((old_dir / "01_side_lift.json").read_text())
    old_restore = json.loads((old_dir / "02_restore_observation.json").read_text())
    start = np.array(old_lift["points"][0]["positions_rad"])
    reference = json.loads((ROOT / "logs/standard_top_down_20261016/repositioned_reference_02/point_000_observation.json").read_text())
    goal = np.array([reference["state"]["joints_rad"][f"joint_{i}"] for i in range(1,8)])
    original_goal = goal.copy()
    endpoint_review = {"searched":False}
    if args.redundant_endpoint:
        from scipy.optimize import least_squares
        from scipy.spatial.transform import Rotation
        desired = kin.forward(goal)
        null = np.linalg.svd(kin.numerical_jacobian(goal))[2][-1]
        fits = []
        def residual(q):
            pose = kin.forward(q)
            return np.r_[1000*(pose[:3,3]-desired[:3,3]),
                         200*Rotation.from_matrix(desired[:3,:3].T@pose[:3,:3]).as_rotvec(),
                         20*np.maximum(abs(gravity(q))/CAPS-.95,0),
                         .001*(q-original_goal)]
        lower = np.maximum(kin.lower_bounds+.02,original_goal-.6)
        upper = np.minimum(kin.upper_bounds-.02,original_goal+.6)
        for offset in (-.5,-.25,0,.25,.5):
            seed = np.clip(original_goal+offset*null,lower+1e-8,upper-1e-8)
            fit = least_squares(residual,seed,bounds=(lower,upper),max_nfev=250,
                                ftol=1e-10,xtol=1e-10,gtol=1e-10)
            pose = kin.forward(fit.x)
            position_error = float(np.linalg.norm(pose[:3,3]-desired[:3,3]))
            rotation_error = float(Rotation.from_matrix(desired[:3,:3].T@pose[:3,:3]).magnitude())
            if fit.success and position_error <= .00015 and rotation_error <= np.deg2rad(.15):
                fits.append((float(max(abs(gravity(fit.x))/CAPS)),fit.x,position_error,rotation_error))
        if fits:
            _,goal,pe,re = min(fits,key=lambda f:f[0])
            endpoint_review = {"searched":True,"candidate_found":True,
                               "position_error_m":pe,"rotation_error_rad":re,
                               "joint_solution_rad":goal.tolist(),"original_joint_solution_rad":original_goal.tolist()}
        else:
            endpoint_review = {"searched":True,"candidate_found":False}
    def screen(waypoints):
        q = dense_segments(waypoints)
        torques = np.array([gravity(v) for v in q])
        return {**load_summary(torques),"sample_count":len(q),
                "joint_margin_passed":all(kin.within_limits(v,.02) for v in q),
                "collision_checked":False,"execution_authorized":False}
    original = [p["positions_rad"] for p in old_lift["points"]+old_restore["points"]]
    candidates = [{"strategy":"coordinated_direct_comparison_only",
                   "waypoints_rad":[start.tolist(),goal.tolist()],
                   **screen([start,goal])}]
    # Fold first while shoulder remains low; then use modest lateral lift.
    for elbow in (1.4,1.7,2.,2.3):
        for lateral in (.35,.55,.75,.95):
            for axial in ((start[2],-.8,-.4,0.) if args.redundant_endpoint else (start[2],)):
                turn = start.copy(); turn[2] = axial
                fold = turn.copy(); fold[3] = elbow
                side = fold.copy(); side[1] = lateral
                waypoints = [start,turn,fold,side,goal]
                result = screen(waypoints)
                candidates.append({"strategy":"fold_then_lateral","elbow_rad":elbow,"lateral_rad":lateral,"axial_rad":float(axial),
                                   "waypoints_rad":[q.tolist() for q in waypoints],**result})
    candidates.sort(key=lambda v:(not v["joint_margin_passed"],v["peak_normalized_gravity"],v["over_cap_sample_fraction"]))
    report = {"offline_only":True,"execution_authorized":False,
              "historical_start_only_not_current_robot":True,"caps_nm":CAPS.tolist(),
              "urdf_sha256":hashlib.sha256(urdf.read_bytes()).hexdigest(),
              "sample_step_rad":.01,"collision_checked":False,
              "old_route":screen(original),"fixed_goal_gravity_nm":gravity(goal).tolist(),
              "original_goal_gravity_nm":gravity(original_goal).tolist(),
              "endpoint_review":endpoint_review,
              "candidates":candidates,
              "warning":"Gravity feedforward cap screening is not motor torque capability, collision clearance, physical accuracy or a safety proof. Do not execute these waypoints."}
    with args.output.open("x") as f: json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k != "candidates"},indent=2))
    print("BEST_GRAVITY_ONLY_CANDIDATE",json.dumps(candidates[0],indent=2))


if __name__ == "__main__": main()
