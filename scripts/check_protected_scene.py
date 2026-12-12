"""Operator-only scene check. No arbitrary input geometry or motion transport."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from scene.protected import verify
from scene.ros_backend import MoveItSceneBackend


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--restore-missing',action='store_true')
    parser.add_argument('--confirmed-idle',action='store_true')
    parser.add_argument('--isolated',action='store_true')
    args = parser.parse_args()
    if args.restore_missing != args.confirmed_idle:
        parser.error('restore requires both --restore-missing and --confirmed-idle')
    domain = int(os.environ.get('ROS_DOMAIN_ID','0'))
    if args.isolated != (domain==73) or (args.isolated and os.environ.get('ROS_LOCALHOST_ONLY')!='1'):
        parser.error('private mode requires localhost domain 73 and vice versa')
    runtime = ROOT/'integrations/codex_openarm_mcp/runtime'
    if args.isolated:
        runtime = runtime/'isolated73'
    import rclpy
    rclpy.init(args=[])
    node = rclpy.create_node('rua_protected_scene_check',use_global_arguments=False)
    try:
        backend = MoveItSceneBackend(node,timeout_sec=4.,isolated=args.isolated)
        prefix = '/openarm_mcp_planning/' if args.isolated else '/'
        if (backend.get_client.srv_name != prefix+'get_planning_scene' or
                backend.apply_client.srv_name != prefix+'apply_planning_scene'):
            raise RuntimeError('unexpected_service_namespace')
        result = verify(backend,runtime,restore=args.restore_missing)
        print(json.dumps(result,allow_nan=False))
        return 0 if result['status'] in ('verified','restored') and not result['maintenance_pending'] else 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__=='__main__':
    sys.exit(main())
