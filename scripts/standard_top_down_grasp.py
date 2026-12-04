#!/usr/bin/env python3
"""Generate standard top-down targets or request one MoveIt plan, never execute."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import yaml
from planning.standard_top_down_grasp import generate_template


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=ROOT/'config/standard_top_down_grasp.yaml')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--plan-observation',action='store_true',
                        help='Call existing MoveIt planner with --plan-only; requires existing ROS planning stack')
    args=parser.parse_args()
    if args.output.exists():
        raise ValueError('Output exists; choose a new session output')
    cfg=yaml.safe_load(args.config.read_text())
    try:
        result=generate_template(cfg)
    except (ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    model=ROOT/cfg['robot_model']
    result['robot_model_sha256']=hashlib.sha256(model.read_bytes()).hexdigest()
    result['created_at']=datetime.now(timezone.utc).isoformat()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x') as h:
        json.dump(result,h,indent=2)
    print(f'Generated geometry candidate: {args.output}; no IK or physical validation claimed')
    if args.plan_observation:
        import numpy as np
        from scipy.spatial.transform import Rotation
        T=np.array(result['key_poses']['observation']['tcp_matrix']);rpy=Rotation.from_matrix(T[:3,:3]).as_euler('xyz')
        output=args.output.with_name(args.output.stem+'_observation_moveit.json')
        if output.exists():
            raise ValueError('Plan output exists')
        command=['/usr/bin/python3',str(ROOT/'scripts/safe_move_to_pose.py'),'right',
                 *[str(x) for x in T[:3,3]],'--roll',str(rpy[0]),'--pitch',str(rpy[1]),'--yaw',str(rpy[2]),
                 '--orientation-mode','fixed','--target-link',cfg['tcp_link'],'--frame-id',cfg['base_frame'],
                 '--position-tolerance','0.003','--orientation-tolerance','0.035',
                 '--yaw-tolerance','0.035','--plan-only','--plan-output',str(output)]
        # Existing planner must already have a reviewed scene, including table/tool.
        # A plan-only request does not initialize or switch any hardware controller.
        subprocess.run(command,cwd=ROOT,check=True,timeout=120)
        print('Observation plan saved; full-path tool/table/scene review still required before execution')


if __name__=='__main__':
    main()
