"""Narrow initial-support departure review, not a global collision exemption.

Pure geometry only. Does not install an ACM, change a scene, or send motion.
"""
import numpy as np
from scipy.spatial.transform import Rotation

PAIR=frozenset(('front_table','current_target_red_cube'))
# Permanently approved by the operator on 2026-12-08. Applies only to
# measured physical samples relative to the initial nominal support contact.
# Nominal departure must still never deepen or re-enter the support surface.
INITIAL_SUPPORT_EXTRA_PENETRATION_M=0.00010


def numerically_below(value, floor):
    # SceneManager.equivalent uses this same numeric representation tolerance.
    # This only reconciles floating-point geometry, not physical clearance.
    return value < floor and not np.isclose(value, floor, rtol=1e-10, atol=1e-12)


def matrix(p):
    t=np.eye(4);t[:3,3]=[p['position'][k] for k in 'xyz']
    t[:3,:3]=Rotation.from_quat([p['orientation'][k] for k in 'xyzw']).as_matrix();return t


def review_clearances(clearances):
    values=np.asarray(clearances,float)
    if values.ndim!=1 or len(values)<2 or not np.isfinite(values).all():raise ValueError('support_departure_evidence_missing')
    if values[-1]<=0:raise ValueError('carried_object_does_not_clear_table')
    # No numeric collision tolerance: no increase beyond the measured initial
    # model overlap, and no re-entry after the first positive clearance.
    initial=min(0.,float(values[0]))
    if numerically_below(float(np.min(values)), initial):raise ValueError('support_penetration_increases')
    positive=np.where(values>0)[0]
    if len(positive) and np.any(values[positive[0]:]<=0):raise ValueError('support_contact_reentry')
    return {'initial_signed_clearance_m':float(values[0]),'final_signed_clearance_m':float(values[-1]),
        'initial_model_overlap_m':-initial,'never_deeper':True,'clears_support':True}


def contacts_eligible(contacts):
    return bool(contacts) and all(frozenset(pair)==PAIR for pair in contacts)


def support_contact_allowed(contacts, gap, initial_clearance):
    if not np.isfinite([gap,initial_clearance]).all():return False
    if not contacts_eligible(contacts) or initial_clearance>0 or gap>0:return False
    return not numerically_below(gap,initial_clearance-INITIAL_SUPPORT_EXTRA_PENETRATION_M)


def install_for_lift(hooks_class):
    """Fixed worker process only, both preparation and execution. No global ACM."""
    def check(self,nominal,seeded):
        import itertools,json,time
        from copy import deepcopy
        from execute_moveit_then_pose6d import physical_reference_samples
        import rclpy
        from rclpy.node import Node
        from moveit_msgs.srv import GetStateValidity
        from sensor_msgs.msg import JointState
        from scene.ros_backend import MoveItSceneBackend
        own=not rclpy.ok()
        if own:rclpy.init()
        node=Node('candidate_support_departure_check');states=[]
        receipt_times=[]
        def receive_state(msg):
            states.append(msg)
            receipt_times.append((time.monotonic_ns(),time.time_ns()))
        node.create_subscription(JointState,'/joint_states',receive_state,10)
        client=node.create_client(GetStateValidity,'/check_state_validity')
        result={'passed':False,'checked':0,'motion_commands':0,'policy':'current_cube_initial_support_departure_only','accepted_support_samples':[]}
        try:
            scene=MoveItSceneBackend(node,timeout_sec=4.).read()
            attached=[a for a in scene['robot_state']['attached_collision_objects'] if a['object']['id']=='current_target_red_cube']
            tables=[o for o in scene['world']['collision_objects'] if o['id']=='front_table']
            if len(attached)!=1 or len(tables)!=1:raise ValueError('support_scene_identity_missing')
            obj=attached[0]['object'];table=tables[0]
            if attached[0]['link_name']!='openarm_right_hand_tcp':raise ValueError('unexpected_carried_frame')
            local=matrix(obj['pose'])@matrix(obj['primitive_poses'][0]);dims=obj['primitives'][0]['dimensions']
            corners=np.array(list(itertools.product(*[[-v/2,v/2] for v in dims])));corners=corners@local[:3,:3].T+local[:3,3]
            plane=matrix(table['pose'])@matrix(table['primitive_poses'][0]);normal=plane[:3,2];point=plane[:3,3]+normal*table['primitives'][0]['dimensions'][2]/2
            def clearance(q):
                tcp=self.model.forward(q);xyz=corners@tcp[:3,:3].T+tcp[:3,3];return float(np.min((xyz-point)@normal))
            reviews=[]
            for path in (nominal,):reviews.append(review_clearances([clearance(q) for q in path]))
            result['path_support_reviews']=reviews
            floor=min(r['initial_signed_clearance_m'] for r in reviews)
            result.update(initial_support_reference_clearance_m=floor,
                initial_support_extra_penetration_allowance_m=INITIAL_SUPPORT_EXTRA_PENETRATION_M,
                physical_sample_minimum_clearance_m=floor-INITIAL_SUPPORT_EXTRA_PENETRATION_M)
            if not client.wait_for_service(timeout_sec=4):raise RuntimeError('collision_service_missing')
            deadline=time.monotonic()+3
            names=list(self.model.joint_names)
            while (not states or not set(names).issubset(states[-1].name)) and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.05)
            if not states or not set(names).issubset(states[-1].name):raise RuntimeError('collision_check_complete_right_state_missing')
            complete_state=deepcopy(states[-1]);actual=[complete_state.position[list(complete_state.name).index(name)] for name in names]
            mono,unix=receipt_times[-1]
            result['collision_joint_state_timing']={
                'ros_header_stamp_ns':complete_state.header.stamp.sec*10**9+complete_state.header.stamp.nanosec,
                'ros_clock_domain':'publisher_clock_unspecified',
                'received_monotonic_ns':mono,'received_unix_ns':unix,
                'joint_names':list(complete_state.name),'positions_rad':list(complete_state.position)}
            anchor=self.out/'anchor_receiver/selected_anchor.json'
            try:
                captured=json.loads(anchor.read_text())
                result['prior_can_anchor']=captured
                result['ros_receive_minus_can_snapshot_s']=mono/1e9-captured['snapshot_t']
            except (OSError,ValueError,KeyError):
                result['prior_can_anchor']=None
            result['can_at_collision_sample']='not_sampled_by_existing_capture; prior CAN anchor is separately timestamped'
            result.update(physical_reference_policy='measured_actual_and_nominal_physical_reference',seeded_commands_are_physical_configurations=False)
            other={name:float(value) for name,value in zip(complete_state.name,complete_state.position) if name not in names}
            sample_only=(getattr(self,'_current_sample_only',False)
                and getattr(self,'_reviewed_other_joint_positions',None)==other)
            # Preserve the checked nominal support baseline. Review the
            # measured-to-reference transition even when the path is reusable.
            steps=max(1,int(np.ceil(np.max(np.abs(nominal[0]-actual))/.01)))
            transition=np.linspace(actual,nominal[0],steps+1)
            result.update(other_joint_positions=other,full_path_rechecked=not sample_only,
                          actual_joint_positions_rad=actual,transition_samples=len(transition))
            samples=transition if sample_only else np.vstack((transition,physical_reference_samples(nominal,seeded,actual)))
            for q in samples:
                req=GetStateValidity.Request();req.group_name='right_arm';req.robot_state.is_diff=True;req.robot_state.joint_state=deepcopy(complete_state)
                positions=list(req.robot_state.joint_state.position)
                for name,value in zip(names,q):positions[list(req.robot_state.joint_state.name).index(name)]=float(value)
                req.robot_state.joint_state.position=positions
                future=client.call_async(req);rclpy.spin_until_future_complete(node,future,timeout_sec=3)
                if not future.done() or future.result() is None:raise RuntimeError('correction_collision_check_timeout')
                response=future.result();result['checked']+=1
                if not response.valid:
                    contacts=[(c.contact_body_1,c.contact_body_2) for c in response.contacts];gap=clearance(q)
                    if not support_contact_allowed(contacts,gap,floor):
                        result.update(contacts=contacts,rejected_q=q.tolist(),signed_clearance_m=gap)
                        raise RuntimeError('actual_bound_correction_corridor_collision')
                    result['accepted_support_samples'].append({'q':q.tolist(),'contacts':contacts,'signed_clearance_m':gap,
                        'additional_penetration_from_initial_m':max(0.,floor-gap),
                        'contact_depths_m':[float(c.depth) for c in response.contacts]})
            result['passed']=True
        finally:
            (self.out/'runtime_correction_corridor.json').write_text(json.dumps(result,indent=2));node.destroy_node()
            if own:rclpy.shutdown()
    hooks_class.check_live_correction_corridor=check
