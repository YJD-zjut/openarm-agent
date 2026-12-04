"""Fixed private-domain, service-only MoveIt diagnostics; never robot execution."""
import os
if os.environ.get('ROS_DOMAIN_ID')!='73' or os.environ.get('ROS_LOCALHOST_ONLY')!='1':
    raise RuntimeError('Private domain required')
import json,signal,time
from pathlib import Path
from http.server import HTTPServer,BaseHTTPRequestHandler
from copy import deepcopy
import numpy as np
from scipy.spatial.transform import Rotation
import rclpy
from moveit_msgs.srv import ApplyPlanningScene,GetPlanningScene,GetPositionIK,GetStateValidity,GetMotionPlan
from moveit_msgs.msg import Constraints,JointConstraint,AttachedCollisionObject,PlanningScene,CollisionObject
from scene_literal import parse_scene
from gripper_evidence import opening_feedback

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'baselines/20261130_agent_grasp_lift_v1/snapshot/project/results/agent_restart_20261130_1796009473715929446'
NAMES=[f'openarm_right_joint{i}' for i in range(1,8)]
SEGMENTS=('to_pregrasp','pregrasp_to_grasp','grasp_to_lift')
SERVICES={'scene':(GetPlanningScene,'get_planning_scene'),'apply':(ApplyPlanningScene,'apply_planning_scene'),
 'ik':(GetPositionIK,'compute_ik'),'valid':(GetStateValidity,'check_state_validity'),'plan':(GetMotionPlan,'plan_kinematic_path')}


def set_pose(pose,matrix):
    t=np.asarray(matrix,float)
    if (t.shape!=(4,4) or not np.isfinite(t).all() or not np.allclose(t[3],[0,0,0,1])
        or not np.allclose(t[:3,:3].T@t[:3,:3],np.eye(3),atol=1e-6) or not np.isclose(np.linalg.det(t[:3,:3]),1)):
        raise ValueError('invalid_rigid_pose')
    pose.position.x,pose.position.y,pose.position.z=map(float,t[:3,3])
    q=Rotation.from_matrix(t[:3,:3]).as_quat()
    pose.orientation.x,pose.orientation.y,pose.orientation.z,pose.orientation.w=map(float,q)


def ik_failure(code):
    return 'ik_unreachable' if code==-31 else 'frame_transform_unavailable' if code==-21 else 'ik_service_error'


class Checker:
    def __init__(self):
        rclpy.init();self.node=rclpy.create_node('isolated_grasp_checker',namespace='openarm_mcp_planning')
        self.clients={k:self.node.create_client(t,'/openarm_mcp_planning/'+name) for k,(t,name) in SERVICES.items()}
        self.deadline=None
        self.default_acm=deepcopy(self.scene().allowed_collision_matrix)
    def call(self,k,req):
        c=self.clients[k]
        if self.deadline is not None and time.monotonic()>=self.deadline:raise RuntimeError('isolated_planning_deadline')
        if not c.wait_for_service(timeout_sec=2):raise RuntimeError('isolated_moveit_unavailable')
        remaining=15 if self.deadline is None else min(15,max(.001,self.deadline-time.monotonic()))
        f=c.call_async(req);rclpy.spin_until_future_complete(self.node,f,timeout_sec=remaining)
        if not f.done() or f.result() is None:raise RuntimeError('isolated_moveit_timeout')
        return f.result()
    def scene(self):
        req=GetPlanningScene.Request();req.components.components=1023
        return self.call('scene',req).scene
    def apply(self,scene):
        req=ApplyPlanningScene.Request();req.scene=scene
        if not self.call('apply',req).success:raise RuntimeError('private_scene_apply_failed')
    def joint_request(self,state):
        request=deepcopy(state);request.is_diff=True
        # Geometry belongs to the private PlanningScene, not per-state ADD ops.
        # Re-sending the attached body can produce a duplicate collision object.
        request.attached_collision_objects=[]
        return request
    def validity(self,state):
        req=GetStateValidity.Request();req.group_name='right_arm';req.robot_state=self.joint_request(state)
        result=self.call('valid',req)
        return {'valid':bool(result.valid),'contacts':[[c.contact_body_1,c.contact_body_2] for c in result.contacts], 'contact_details':[{'body1':c.contact_body_1,'body2':c.contact_body_2,'depth_m':float(c.depth),'position_m':[float(c.position.x),float(c.position.y),float(c.position.z)],'normal':[float(c.normal.x),float(c.normal.y),float(c.normal.z)]} for c in result.contacts]}
    def plan(self,start,end):
        # Reuse the sealed plan_agent_selected_pregrasp_live request settings.
        start_check=self.validity(start)
        if not start_check['valid']:return {'path_validated':False,'failure_type':'start_state_collision','contacts':start_check['contacts']}
        request=GetMotionPlan.Request();r=request.motion_plan_request;r.group_name='right_arm'
        r.start_state=deepcopy(start);r.start_state.is_diff=False
        r.start_state.attached_collision_objects=deepcopy(self.scene().robot_state.attached_collision_objects)
        r.num_planning_attempts=10;r.allowed_planning_time=10.
        r.max_velocity_scaling_factor=.15;r.max_acceleration_scaling_factor=.1;r.pipeline_id='ompl'
        con=Constraints()
        for n in NAMES:
            q=float(end.joint_state.position[list(end.joint_state.name).index(n)])
            con.joint_constraints.append(JointConstraint(joint_name=n,position=q,tolerance_above=.00001,tolerance_below=.00001,weight=1.))
        r.goal_constraints=[con];response=self.call('plan',request).motion_plan_response
        trajectory=response.trajectory.joint_trajectory
        row={'plan_error_code':response.error_code.val,'path_validated':False,'path_kind':'MoveIt OMPL joint path, not an execution Cartesian corridor',
             'trajectory':{'joint_names':list(trajectory.joint_names),'points':[list(p.positions) for p in trajectory.points]},
             'failure_type':None,'checked_waypoints':0}
        if response.error_code.val!=1 or not trajectory.points:
            row['failure_type']={-10:'start_state_collision',-12:'goal_state_collision',-6:'planning_timeout',-2:'path_validation_failed'}.get(response.error_code.val,'path_plan_failed');return row
        for point in trajectory.points:
            state=deepcopy(start)
            for name,value in zip(trajectory.joint_names,point.positions):
                state.joint_state.position[list(state.joint_state.name).index(name)]=float(value)
            check=self.validity(state);row['checked_waypoints']+=1
            if not check['valid']:
                row.update(failure_type='path_collision',contacts=check['contacts'],contact_details=check['contact_details']);return row
        row['path_validated']=True
        return row
    def check(self,data, *, endpoints_only=False):
        self.deadline=time.monotonic()+50 # transport/compute budget, not a motion gate
        import xml.etree.ElementTree as ET
        urdf=ET.parse(ROOT/'baselines/20261130_agent_grasp_lift_v1/snapshot/project/generated/v10_bimanual_stock_gravity.urdf')
        origin=urdf.getroot().find("joint[@name='openarm_body_world_joint']/origin")
        if any(float(v)!=0 for k in ('xyz','rpy') for v in origin.attrib[k].split()):raise ValueError('world_base_transform_not_identity')
        required={'poses','right_positions','object_pose_base','planning_scenario','replay_case_id','observation_received_unix_ns'}
        live = data.get('planning_scenario') == 'live_observation'
        if set(data)!=(required | {'live_context'} if live else required):raise ValueError('invalid_fields')
        if data['planning_scenario'] not in ('recorded_scene','post_open_feedback','live_observation'):raise ValueError('unknown_planning_scenario')
        q=np.asarray(data['right_positions'],float)
        if q.shape!=(7,) or not np.isfinite(q).all():raise ValueError('invalid_state')
        if set(data['poses'])!={'pregrasp','grasp','lift'}:raise ValueError('invalid_pose_names')
        existing=self.scene()
        managed={'current_target_red_cube','right_d435_bracket_envelope'}
        attached_managed=[a for a in existing.robot_state.attached_collision_objects if a.object.id in managed]
        if attached_managed:
            clear=PlanningScene();clear.is_diff=True;clear.robot_state.is_diff=True
            for old in attached_managed:
                detach=AttachedCollisionObject();detach.link_name=old.link_name;detach.object.id=old.object.id;detach.object.operation=CollisionObject.REMOVE
                clear.robot_state.attached_collision_objects.append(detach)
            self.apply(clear)
        actual=self.scene()
        old_world={o.id for o in actual.world.collision_objects}
        if managed & old_world:
            clear=PlanningScene();clear.is_diff=True;clear.robot_state.is_diff=True
            for oid in managed & old_world:
                remove=CollisionObject();remove.id=oid;remove.operation=CollisionObject.REMOVE
                clear.world.collision_objects.append(remove)
            self.apply(clear)
        scene=parse_scene((BASE/'scene_before.txt').read_text());scene.is_diff=True;scene.robot_state.is_diff=True
        if not scene.allowed_collision_matrix.entry_names:scene.allowed_collision_matrix=deepcopy(self.default_acm)
        for name,value in zip(NAMES,q):scene.robot_state.joint_state.position[list(scene.robot_state.joint_state.name).index(name)]=float(value)
        feedback=None
        if live:
            context=data['live_context'];feedback=context['gripper']
            if (feedback['revision']!=context['revision'] or feedback['pairing']!='exact_ros_stamp_and_seven_positions'
                or feedback['joint_names']!=['openarm_right_finger_joint1']
                or str(data['observation_received_unix_ns']) not in context['revision']
                or context['table_plane']['revision'] != context['revision']):
                raise ValueError('live_state_provenance_mismatch')
            position=feedback['positions'][0]
            if type(position) not in (int,float) or not np.isfinite(position):raise ValueError('invalid_live_gripper')
            for name in ('openarm_right_finger_joint1','openarm_right_finger_joint2'):
                scene.robot_state.joint_state.position[list(scene.robot_state.joint_state.name).index(name)]=position
        if data['planning_scenario']=='post_open_feedback':
            if data['replay_case_id']!='post_open_observation':raise ValueError('gripper_scenario_observation_mismatch')
            feedback=opening_feedback(BASE,data['observation_received_unix_ns'])
            for name in ('openarm_right_finger_joint1','openarm_right_finger_joint2'):
                scene.robot_state.joint_state.position[list(scene.robot_state.joint_state.name).index(name)]=feedback['position_m']
        support_comparison=None
        if live or os.environ.get('OPENARM_ISOLATED_SUPPORT_COMPARISON')=='1':
            # User-approved diagnostic only; fixed audit file, never model URL/path.
            audit=json.loads((ROOT/'integrations/codex_openarm_mcp/acceptance/stage3_5_geometry_audit/report.json').read_text())
            row={'revision': data['live_context']['revision'], 'source_files': {},
                 'same_frame_table_fit': data['live_context']['table_plane']} if live else next(r for r in audit['results'] if r['case']==data['replay_case_id'])
            if type(data['observation_received_unix_ns']) is not int or str(data['observation_received_unix_ns']) not in row['revision']:
                raise ValueError('support_comparison_revision_mismatch')
            import hashlib
            for name,digest in row['source_files'].items():
                source=(BASE/name).resolve()
                if not source.is_relative_to(BASE.resolve()) or hashlib.sha256(source.read_bytes()).hexdigest()!=digest:
                    raise ValueError('support_comparison_source_changed')
            sys_path=str(ROOT)
            import sys
            if sys_path not in sys.path:sys.path.insert(0,sys_path)
            from scripts.add_measured_table_scene import box_from_plane
            table=next(o for o in scene.world.collision_objects if o.id=='front_table')
            dimensions=list(table.primitives[0].dimensions)
            # Preserve original top-center XY, not the box-center shift induced
            # by the old tilted normal.
            old_rotation=Rotation.from_quat([table.pose.orientation.x,table.pose.orientation.y,table.pose.orientation.z,table.pose.orientation.w]).as_matrix()
            old_center=np.array([table.pose.position.x,table.pose.position.y,table.pose.position.z])
            old_top=old_center+old_rotation[:,2]*dimensions[2]/2
            fit=row['same_frame_table_fit']
            box=box_from_plane({'normal':fit['normal'],'offset_d':fit['offset_d']},length=dimensions[0],width=dimensions[1],height=dimensions[2],front_x=float(old_top[0]-dimensions[0]/2),center_y=float(old_top[1]),margin=0.)
            matrix=np.eye(4);matrix[:3,:3]=box['rotation'];matrix[:3,3]=box['center_xyz'];set_pose(table.pose,matrix)
            support_comparison={'case':data['replay_case_id'],'source_revision':row['revision'],'dimensions_unchanged':dimensions,'top_center_xy_unchanged':old_top[:2].tolist(),'margin_m':0.,'box':box,'production_scene_changed':False}
        target=next(o for o in scene.world.collision_objects if o.id=='current_target_red_cube')
        if target.header.frame_id!='world':raise ValueError('unexpected_target_frame')
        set_pose(target.pose,data['object_pose_base']);self.apply(scene)
        before=self.scene()
        if any(a.object.id=='current_target_red_cube' for a in before.robot_state.attached_collision_objects):
            raise RuntimeError('private_initial_target_still_attached')
        if sum(o.id=='current_target_red_cube' for o in before.world.collision_objects)!=1:
            raise RuntimeError('private_initial_target_world_count:'+str([o.id for o in before.world.collision_objects]))
        out={'valid':True,'source':'isolated_moveit','domain_id':73,'namespace':'/openarm_mcp_planning',
             'ready_for_execution':False,'motion_plan_validated':False,'geometry_validated':False,
             'scene_objects':[o.id for o in before.world.collision_objects],
             'attached_objects':[o.object.id for o in before.robot_state.attached_collision_objects],
             'planning_scenario':data['planning_scenario'],'gripper_evidence':feedback,'support_comparison':support_comparison,
             'assumptions':['Historical left arm and gripper values, not live feedback.','Calibration/contact offset remain unverified.',
                            'Lift uses explicitly hypothetical rigid attachment, not evidence of grasp success.','No added ACM or touch-link exemptions.'],
             'goals':{},'segments':{},'failure_type':None,'hardware_actions':0,'production_scene_writes':0}
        if live:
            out['assumptions'][0]='Left arm state unknown: historical left model only. Finger1 from exact live message; finger2 follows existing URDF mimic, not independent measurement.'
            out['evidence_scope']='live_right_state_and_RGBD_with_unverified_calibration_and_historical_left_model; diagnostic planning only'
        seed=deepcopy(scene.robot_state);states={}
        for name,matrix in data['poses'].items():
            req=GetPositionIK.Request();r=req.ik_request;r.group_name='right_arm';r.ik_link_name='openarm_right_hand_tcp'
            r.robot_state=self.joint_request(seed);r.avoid_collisions=False;r.timeout.sec=2;r.pose_stamped.header.frame_id='world';set_pose(r.pose_stamped.pose,matrix)
            ik=self.call('ik',req);row={'ik_error_code':ik.error_code.val,'collision_valid':None,'contacts':[],'failure_type':None}
            out['goals'][name]=row
            if ik.error_code.val!=1:row['failure_type']=ik_failure(ik.error_code.val);continue
            state=ik.solution;states[name]=state;seed=state
            check=self.validity(state);row.update(collision_valid=check['valid'],contacts=check['contacts'],contact_details=check['contact_details'],
                joint_positions={n:float(state.joint_state.position[list(state.joint_state.name).index(n)]) for n in NAMES})
            if not check['valid']:row['failure_type']='collision_failed'
        if endpoints_only:
            # Offline finite screening only. Same IK requests, seed progression,
            # limits and collision checks; never call a planner or attach here.
            out['diagnostic_mode']='endpoints_only_not_full_path_validation'
            out['segments']={name:{'path_validated':False,'status':'not_requested',
                                  'failure_type':'endpoint_screen_only'} for name in SEGMENTS}
            out['failure_types']=list(dict.fromkeys(row['failure_type'] for row in out['goals'].values() if row.get('failure_type')))
            out['failure_type']=out['failure_types'][0] if out['failure_types'] else None
            out['all_endpoints_valid']=all(row.get('ik_error_code')==1 and row.get('collision_valid') is True for row in out['goals'].values())
            out['scene_writes_scope']='private_domain73_only'
            self.deadline=None
            return out
        for segment,start_key,end_key in [('to_pregrasp',None,'pregrasp'),('pregrasp_to_grasp','pregrasp','grasp')]:
            start=scene.robot_state if start_key is None else states.get(start_key)
            end=states.get(end_key)
            if start is None or end is None or out['goals'][end_key]['collision_valid'] is not True or (start_key and out['goals'][start_key]['collision_valid'] is not True):
                out['segments'][segment]={'path_validated':False,'failure_type':'endpoint_invalid','status':'not_planned'}
            else:out['segments'][segment]=self.plan(start,end)
        # Lift must include the target geometry moving with TCP, not leave a stale
        # world cube behind. Attach only in the private hypothetical scene.
        if 'grasp' in states and 'lift' in states and out['goals']['grasp']['collision_valid'] is True:
            attached=AttachedCollisionObject();attached.link_name='openarm_right_hand_tcp';attached.object=deepcopy(target)
            attached.object.header.frame_id='openarm_right_hand_tcp';relative=np.linalg.inv(np.asarray(data['poses']['grasp']))@np.asarray(data['object_pose_base'])
            set_pose(attached.object.pose,relative);attached.touch_links=[]
            # Explicit two-phase move in the single-request private worker.
            # Do not remove and attach the same id in one diff: MoveIt may
            # consume the world copy during attachment and reject REMOVE again.
            remove_scene=PlanningScene();remove_scene.is_diff=True;remove_scene.robot_state.is_diff=True
            remove=CollisionObject();remove.id=target.id;remove.header.frame_id='world';remove.operation=CollisionObject.REMOVE
            remove_scene.world.collision_objects=[remove];self.apply(remove_scene)
            if any(o.id==target.id for o in self.scene().world.collision_objects):raise RuntimeError('private_world_remove_unconfirmed')
            carried=PlanningScene();carried.is_diff=True
            carried.robot_state=deepcopy(states['grasp']);carried.robot_state.is_diff=True
            carried.robot_state.attached_collision_objects=[attached]
            self.apply(carried)
            saved=self.scene()
            world_ids=[o.id for o in saved.world.collision_objects]
            attached_ids=[o.object.id for o in saved.robot_state.attached_collision_objects]
            out['carried_scene_identity']={'world_ids':world_ids,'attached_ids':attached_ids}
            if target.id in world_ids or attached_ids.count(target.id)!=1:
                out.update(failure_type='private_object_lifecycle_inconsistent',unchecked_segments=['grasp_to_lift'],unimplemented_segments=[])
                return out
            start=deepcopy(saved.robot_state);end=deepcopy(start)
            for n in NAMES:end.joint_state.position[list(end.joint_state.name).index(n)]=states['lift'].joint_state.position[list(states['lift'].joint_state.name).index(n)]
            start_check=self.validity(start);end_check=self.validity(end)
            if not start_check['valid'] or not end_check['valid']:
                out['segments']['grasp_to_lift']={'path_validated':False,'failure_type':'object_support_geometry_inconsistent' if start_check['contacts'] and all(set(pair)=={'front_table','current_target_red_cube'} for pair in start_check['contacts']) else 'carried_object_endpoint_collision',
                    'start':start_check,'end':end_check,'hypothetical_attachment':True}
            else:
                out['segments']['grasp_to_lift']={**self.plan(start,end),'hypothetical_attachment':True}
        else:out['segments']['grasp_to_lift']={'path_validated':False,'failure_type':'grasp_endpoint_invalid','status':'not_planned'}
        out['pregrasp_motion_plan_validated']=out['segments']['to_pregrasp']['path_validated']
        # Backwards-compatible pregrasp summaries, never substitute these for the full chain.
        summary=out['segments']['to_pregrasp']
        out['goals'].get('pregrasp',{}).update({k:v for k,v in summary.items() if k!='failure_type'})
        out['goals'].get('pregrasp',{})['path_failure_type']=summary.get('failure_type')
        out['unchecked_segments']=[name for name,row in out['segments'].items() if row.get('status')=='not_planned']
        out['unimplemented_segments']=[]
        out['failure_types']=list(dict.fromkeys([r['failure_type'] for r in [*out['goals'].values(),*out['segments'].values()] if r.get('failure_type')]))
        out['failure_type']=out['failure_types'][0] if out['failure_types'] else None
        out['motion_plan_validated']=all(out['segments'][name]['path_validated'] for name in SEGMENTS)
        out['scene_writes_scope']='private_domain73_only'
        self.deadline=None
        return out


checker=None
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def reply(self,status,body):
        data=json.dumps(body,allow_nan=False).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path!='/health':return self.reply(404,{'error':'route_denied'})
        return self.reply(200,{'source':'isolated_moveit','domain_id':73,'execution_enabled':False})
    def do_POST(self):
        if self.path!='/check':return self.reply(404,{'error':'route_denied'})
        self.connection.settimeout(5)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<65536:return self.reply(413,{'error':'body_limit'})
            self.reply(200,checker.check(json.loads(self.rfile.read(size))))
        except Exception as e:
            self.reply(200,{'valid':False,'source':'isolated_moveit','domain_id':73,'namespace':'/openarm_mcp_planning',
                'failure_type':str(e)[:100],'motion_plan_validated':False,'ready_for_execution':False,'hardware_actions':0,'production_scene_writes':0})
        finally:checker.deadline=None
def main():
    global checker
    checker=Checker()
    server=HTTPServer(('127.0.0.1',18766),Handler)
    def stop(signum,frame):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();checker.node.destroy_node();rclpy.try_shutdown()

if __name__=='__main__':main()
