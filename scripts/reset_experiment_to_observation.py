#!/usr/bin/env python3
"""Operator-confirmed empty-gripper experiment reset, then original guarded observation move.

Run in the normal sourced robot environment:
  python3 scripts/reset_experiment_to_observation.py --object-removed --execute
No actuator parameters, collision rules or retained commands are changed here.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
ADAPTER=ROOT/'integrations/codex_openarm_mcp'


async def capture(directory):
    import base64
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    params=StdioServerParameters(command=str(ADAPTER/'.venv/bin/python'),
        args=['-I','-B','-m','openarm_mcp.server','--bridge','--grasp-preview'],cwd=str(ROOT))
    with (directory/'capture.log').open('w') as log:
        async with stdio_client(params,errlog=log) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                result=await session.call_tool('get_robot_snapshot',{'detail':'decision'})
                snapshot=result.structured_content or {}
                if not snapshot.get('valid'):raise RuntimeError('current_snapshot_unavailable')
                (directory/'snapshot.json').write_text(result.model_dump_json())
                for i,block in enumerate(b for b in result.content if b.type=='image'):
                    (directory/f'camera_{i+1}.jpg').write_bytes(base64.b64decode(block.data))
                # Existing red-cube segmentation, full fixed-camera image. No
                # Agent target/pose and no new vision implementation.
                sys.path.insert(0,str(ROOT/'src'))
                import cv2
                import numpy as np
                from perception.wrist_top_face import detect_red_top_face_candidate
                image=cv2.imread(str(directory/'camera_1.jpg'))
                polygon=detect_red_top_face_candidate(image).polygon_px
                h,w=image.shape[:2]
                low=np.maximum(polygon.min(axis=0)-1,0);high=np.minimum(polygon.max(axis=0)+1,[w-1,h-1])
                box=[float(low[0]/w*1000),float(low[1]/h*1000),float(high[0]/w*1000),float(high[1]/h*1000)]
                (directory/'reset_roi.json').write_text(json.dumps({'source':'existing detect_red_top_face_candidate; reset scene only','bbox_1000':box}))
                result=await session.call_tool('prepare_grasp_preview',{
                    'snapshot_id':snapshot['snapshot_id'],'camera_name':'d415',
                    'object_id':'red_cube','strategy':'auto','bbox_1000':box})
                (directory/'current_geometry.json').write_text(result.model_dump_json())


def checked_previous_operations(runtime):
    """Never erase an active/unknown operation or interrupted physical record."""
    if (runtime/'attempts/active.json').exists():raise RuntimeError('active_attempt_requires_resolution')
    if (runtime/'interrupted_motion.json').exists():raise RuntimeError('interrupted_motion_requires_resolution')
    from openarm_mcp.stage_evidence import StageEvidence
    stage=StageEvidence().current()
    if stage.get('phase') not in ('global','local','approached','aligned','closed','lifted','general'):
        raise RuntimeError('actual_stage_unknown_no_reset')
    return stage


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--object-removed',action='store_true',help='Operator confirms no object remains held; remove hands from robot workspace before execution')
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--capture-only',type=Path,help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.capture_only:
        import asyncio
        asyncio.run(capture(args.capture_only));return
    if not args.object_removed:parser.error('--object-removed is the once-per-reset operator confirmation, not an automatic holding inference')
    sys.path[:0]=[str(ROOT/'src'),str(ADAPTER/'src'),str(ADAPTER/'execution_worker')]
    runtime=ADAPTER/'runtime'
    stage=checked_previous_operations(runtime)
    out=runtime/'experiment_reset'/str(time.time_ns());out.mkdir(parents=True)
    (out/'operator_reset.json').write_text(json.dumps({'operator_object_removed':True,
        'execute_requested':args.execute,'created_unix_ns':time.time_ns(),'previous_stage':stage},indent=2))
    subprocess.run([str(ADAPTER/'.venv/bin/python'),'-I',str(Path(__file__).resolve()),'--capture-only',str(out)],check=True,cwd=ROOT)
    import rclpy
    import numpy as np
    from scene.manager import SceneManager,pose
    from scene.ros_backend import MoveItSceneBackend
    from controllers.serial_chain_kinematics import SerialChainKinematics
    from task_runtime.runtime_reader import PassiveRuntimeReader
    rclpy.init();node=rclpy.create_node('operator_experiment_reset');reader=None
    try:
        model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
        reader=PassiveRuntimeReader(node,model,ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json',root=ROOT,bus='can0',read_timeout_s=4.)
        actual=reader();(out/'actual.json').write_text(json.dumps(actual,indent=2))
        backend=MoveItSceneBackend(node,timeout_sec=4.)
        scene=backend.read(planning_context=True);(out/'scene_before.json').write_text(json.dumps(scene,indent=2))
        manager=SceneManager(backend,out/'scene_state.json',json.loads((ROOT/'config/scene/measured_20261130.json').read_text())['protected'])
        manager._check_protected(scene)
        attached=scene['robot_state']['attached_collision_objects']
        payload=[a for a in attached if a.get('object',{}).get('id') not in manager.protected]
        if any(a['object']['id']!='current_target_red_cube' for a in payload):raise RuntimeError('other_payload_requires_existing_scene_reconciliation')
        preview=json.loads((out/'current_geometry.json').read_text()).get('structured_content') or {}
        surface=(preview.get('geometry_evidence') or {}).get('surface')
        # A visible cube is kept at newly observed geometry, never erased to
        # speed up planning. Missing geometry is not proof the cube is absent.
        if not surface:raise RuntimeError('current_cube_geometry_unavailable; preserve scene and inspect capture')
        normal=np.asarray(surface['normal_base']);major=np.asarray(surface['major_axis_base'])
        transform=np.eye(4);transform[:3,:3]=np.c_[major,np.cross(normal,major),normal]
        transform[:3,3]=np.asarray(surface['top_center_base_m'])-.025*normal
        obj={'id':'current_target_red_cube','header':{'frame_id':'world'},'pose':pose(transform),
            'primitives':[{'type':1,'dimensions':[.05,.05,.05]}],'primitive_poses':[pose(np.eye(4))],'operation':0}
        if not args.execute:
            print(json.dumps({'status':'reset_review_only','artifacts':str(out),'hardware_commands':0}));return
        checked_previous_operations(runtime)
        # This is reconciliation of the operator's actual removal, not an
        # unconfirmed release, motion receipt or collision exemption.
        if payload:
            manager.records[obj['id']]={'state':'ATTACHED','attachment':payload[0]}
            manager.release_candidate(obj['id'])
            manager.confirm_release(obj['id'],obj,evidence_revision=preview['revision'],released=True,in_region=True)
        else:manager.update_world(obj,revision=preview['revision'])
        (out/'scene_after.json').write_text(json.dumps(backend.read(planning_context=True),indent=2))
        # Preserve original immutable results and measured retained reference.
        # Only the completed trial's current-stage pointers are archived. No
        # lock, execution claim, bundle or retained command is deleted/edited.
        archive=out/'previous_runtime';archive.mkdir()
        from openarm_mcp.stage_evidence import StageEvidence
        marker,record=StageEvidence().general_record(actual['driver_pid'])
        if marker and marker.get('status')!='succeeded':raise RuntimeError('general_operation_unknown_no_reset')
        for name in ('observation_stage.json','general_operation.json'):
            p=runtime/name
            if p.exists():p.rename(archive/name)
        (out/'reset_completed.json').write_text(json.dumps({'completed_unix_ns':time.time_ns(),
            'reason':'operator-confirmed object removed; current observed cube restored to world',
            'retained_reference_modified':False,'previous_physical_receipts_preserved':True},indent=2))
    finally:
        if reader:reader.close()
        node.destroy_node();rclpy.shutdown()
    command=[sys.executable,str(ROOT/'scripts/initialize_observation_pose.py'),'--execute']
    result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True)
    (out/'observation_stdout.log').write_text(result.stdout);(out/'observation_stderr.log').write_text(result.stderr)
    print(result.stdout);print(json.dumps({'returncode':result.returncode,'artifacts':str(out)}))
    if result.returncode:raise SystemExit(result.returncode)


if __name__=='__main__':main()
