"""MoveIt plan-only, request-local held-object scene; NO execution option.

Does not call ApplyPlanningScene or publish joint/gripper commands. Supplied
planning tolerances are preview settings only, never hardware admission rules.
"""
import argparse, json, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from scene.manager import pose
from scene.ros_backend import ros_fields


def main():
    import rclpy
    from rclpy.action import ActionClient
    from moveit_msgs.action import MoveGroup
    from moveit_msgs.msg import Constraints, PositionConstraint, OrientationConstraint, CollisionObject
    from geometry_msgs.msg import Pose
    from shape_msgs.msg import SolidPrimitive
    from rosidl_runtime_py.set_message import set_message_fields
    from rosidl_runtime_py.convert import message_to_ordereddict
    from sensor_msgs.msg import JointState
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('preview',type=Path);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--start-state-json',type=Path,help='Explicit historical/synthetic JointState fixture, never a physical-state claim')
    p.add_argument('--goal-key',choices=['preplace_base_tcp','base_tcp'],required=True)
    p.add_argument('--position-tolerance-m',type=float,required=True)
    p.add_argument('--orientation-tolerance-rad',type=float,required=True)
    a=p.parse_args();data=json.loads(a.preview.read_text())
    if data['status']!='preview':raise ValueError('no_place_candidate')
    if a.output.exists():raise ValueError('output_exists')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    rclpy.init();node=rclpy.create_node('place_preview_plan_only');states=[]
    node.create_subscription(JointState,'/joint_states',states.append,10)
    def wait(f,seconds):
        end=time.monotonic()+seconds
        while not f.done() and time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
        if not f.done() or f.result() is None:raise RuntimeError('planning_response_missing')
        return f.result()
    report={'planning_only':True,'hardware_commands':0,'live_scene_mutations':0,
            'goal_key':a.goal_key,'source':str(a.preview),'execution_authorized':False}
    try:
        end=time.monotonic()+4
        while not states and time.monotonic()<end:rclpy.spin_once(node,timeout_sec=.05)
        if not states:raise RuntimeError('joint_state_missing')
        if a.start_state_json:
            state=JointState();set_message_fields(state,json.loads(a.start_state_json.read_text()));states=[state]
        report['start_state_source']=str(a.start_state_json) if a.start_state_json else 'ROS_joint_states_NOT_independent_physical_verification'
        report['joint_state']=dict(message_to_ordereddict(states[-1]))
        goal=MoveGroup.Goal();goal.planning_options.plan_only=True
        diff=goal.planning_options.planning_scene_diff;diff.is_diff=True;diff.robot_state.is_diff=True
        attachment=data['request_local_attachment'];oid=attachment['object']['id']
        for old in [oid,'lifted_red_block']:
            removal=CollisionObject();removal.id=old;removal.operation=CollisionObject.REMOVE;diff.world.collision_objects.append(removal)
        from moveit_msgs.msg import AttachedCollisionObject
        attached=AttachedCollisionObject();set_message_fields(attached,ros_fields(attachment))
        diff.robot_state.attached_collision_objects=[attached]
        goal.request.start_state.is_diff=True;goal.request.start_state.joint_state=states[-1]
        goal.request.group_name='right_arm';goal.request.allowed_planning_time=8.;goal.request.num_planning_attempts=1
        goal.request.max_velocity_scaling_factor=.10;goal.request.max_acceleration_scaling_factor=.08
        target=Pose();set_message_fields(target,pose(data[a.goal_key]));c=Constraints()
        pc=PositionConstraint();pc.header.frame_id='world';pc.link_name='openarm_right_hand_tcp';pc.weight=1.
        sphere=SolidPrimitive();sphere.type=SolidPrimitive.SPHERE;sphere.dimensions=[a.position_tolerance_m]
        pc.constraint_region.primitives=[sphere];pc.constraint_region.primitive_poses=[target];c.position_constraints=[pc]
        oc=OrientationConstraint();oc.header.frame_id='world';oc.link_name=pc.link_name;oc.orientation=target.orientation;oc.weight=1.
        oc.absolute_x_axis_tolerance=oc.absolute_y_axis_tolerance=oc.absolute_z_axis_tolerance=a.orientation_tolerance_rad
        c.orientation_constraints=[oc];goal.request.goal_constraints=[c]
        client=ActionClient(node,MoveGroup,'/move_action')
        if not client.wait_for_server(timeout_sec=4):raise RuntimeError('moveit_unavailable')
        handle=wait(client.send_goal_async(goal),5)
        if not handle.accepted:raise RuntimeError('planning_rejected')
        result=wait(handle.get_result_async(),25).result
        report.update(error_code=result.error_code.val,success=result.error_code.val==1,
            trajectory=dict(message_to_ordereddict(result.planned_trajectory)),
            request=dict(message_to_ordereddict(goal)))
    except Exception as exc:report.update(success=False,error=str(exc))
    finally:
        a.output.write_text(json.dumps(report,indent=2));node.destroy_node();rclpy.shutdown()
    print(json.dumps({k:v for k,v in report.items() if k not in ['request','trajectory','joint_state']}))
if __name__=='__main__':main()
