#!/usr/bin/env python3
"""Activate the isolated measured-opening hardware; no task trajectory."""
from pathlib import Path
import time
import subprocess
import j4_terminal_test as original
ROOT=Path(__file__).resolve().parents[1]
original.MANIFEST=ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json'
base_run=original.run
def run(argv,log):
    argv=[str(x).replace('validate_stage3_baseline_rollback_startup.py','validate_stage3_measured_gripper_startup.py') for x in argv]
    return base_run(argv,log)
original.run=run
if __name__=='__main__':
    out=ROOT/'logs'/('measured_gripper_startup_'+time.strftime('%Y%m%d_%H%M%S'))
    out.mkdir(exist_ok=False)
    original.startup(out)
    # Complete the existing forward-to-JTC handoff prerequisites without
    # activating JTC or changing the retained forward controller reference.
    controllers=subprocess.run(['ros2','control','list_controllers'],
        check=True,capture_output=True,text=True).stdout
    if 'right_joint_trajectory_controller' not in controllers:
        subprocess.run(['ros2','run','controller_manager','spawner',
                        'right_joint_trajectory_controller','--inactive'],check=True)
