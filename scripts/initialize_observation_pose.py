#!/usr/bin/env python3
"""Operator-requested fixed observation initialization through original guards."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
ADAPTER=ROOT/'integrations/codex_openarm_mcp'
sys.path[:0]=[str(ROOT/'src'),str(ADAPTER/'src'),str(ADAPTER/'execution_worker')]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--return-to-observation',action='store_true',
        help='Explicit operator-requested return from known preclosure stage; fresh planning, no gripper commands')
    args=parser.parse_args()
    import rclpy
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.runtime_reader import PassiveRuntimeReader
    from task_runtime.moveit_port import MoveItPlanningPort
    from scene.ros_backend import MoveItSceneBackend
    from scene.manager import SceneManager
    from observation_pose import prepare_bundle
    from runner import run
    out=ADAPTER/'runtime/initialization'/str(time.time_ns())
    out.mkdir(parents=True)
    rclpy.init();node=rclpy.create_node('fixed_observation_initialization');reader=None
    try:
        model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
        reader=PassiveRuntimeReader(node,model,ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',root=ROOT,bus='can0',read_timeout_s=4.)
        actual=reader()
        backend=MoveItSceneBackend(node,timeout_sec=4.)
        protected=json.loads((ROOT/'config/scene/measured_20261130.json').read_text())['protected']
        scene=backend.read();SceneManager(backend,out/'scene.json',protected)._check_protected(scene)
        settings=dict(motion_seconds=8,opening_target_m=.044,opening_samples=33,joint_goal_tolerance_rad=.00001,
            allowed_planning_time_s=10.,planning_attempts=10,velocity_scaling=.15,acceleration_scaling=.1,
            collision_sample_spacing_rad=.01,service_timeout_s=4.,planning_timeout_s=25.,opening_duration_s=3.,opening_steps=20)
        port=MoveItPlanningPort(node,model,out/'plans',settings)
        revision='observation_initialization:'+str(time.time_ns())
        bundle=ADAPTER/'runtime/skills'/('observation_init_'+str(time.time_ns()))
        result=prepare_bundle(bundle,catalog={'source':'robot_bridge','phase':'global','revisions':{'d415':revision}},state={'robot':actual},port=port,initialization=not args.return_to_observation,operator_return=args.return_to_observation)
        (out/'preparation.json').write_text(json.dumps(result,indent=2))
        if result.get('status')=='succeeded' and args.execute:
            result=run(bundle.name,'move_to_observation_pose',execute=True)
        (out/'result.json').write_text(json.dumps(result,indent=2))
        print(json.dumps(result))
    finally:
        if reader:reader.close()
        node.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()
