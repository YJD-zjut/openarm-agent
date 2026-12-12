"""One isolated MoveIt experiment using the existing service-only checker."""
from copy import deepcopy
from pathlib import Path
import sys
import json
import time
import numpy as np
from server import BASE, Checker, NAMES, parse_scene, set_pose, rclpy


def geometry(scene):
    return {o.id:(list(o.primitives[0].dimensions),[o.pose.position.x,o.pose.position.y,o.pose.position.z])
            for o in scene.world.collision_objects}


def check(out, worker):
    proposal = json.loads((out/'shadow.json').read_text())
    assert proposal['mode']=='shadow' and not proposal['applied']
    assert proposal['source']['frame']=='openarm_body_link0'
    initial = worker.scene()
    if initial.world.collision_objects or initial.robot_state.attached_collision_objects:
        raise RuntimeError('fresh_private_scene_required')
    scene = parse_scene((BASE/'scene_before.txt').read_text())
    scene.is_diff = scene.robot_state.is_diff = True
    scene.allowed_collision_matrix = deepcopy(worker.default_acm)
    template = next(o for o in scene.world.collision_objects if o.id=='current_target_red_cube')
    assert template.header.frame_id=='world'
    scene.world.collision_objects.remove(template)  # offline input template only
    assert {o.id for o in scene.world.collision_objects}=={'front_table'}
    assert [a.object.id for a in scene.robot_state.attached_collision_objects]==['right_d435_bracket_envelope']
    def add(name, center, dims):
        obj = deepcopy(template)
        obj.id = 'shadow_'+proposal['version'][:12]+'_'+name
        obj.primitives[0].dimensions = list(map(float,dims))
        pose = np.eye(4)
        pose[:3,3] = center
        set_pose(obj.pose,pose)
        set_pose(obj.primitive_poses[0],np.eye(4))
        scene.world.collision_objects.append(obj)
    add('target',proposal['box_center_m'],proposal['box_dimensions_m'])
    for i,center in enumerate(proposal['residual_centers_m']):
        add(str(i),center,[proposal['residual_voxel_m']]*3)
    expected=geometry(scene)
    def read():
        actual=worker.scene()
        values=geometry(actual)
        if (values.keys()!=expected.keys() or any(not np.allclose(values[k],expected[k]) for k in expected)
                or [a.object.id for a in actual.robot_state.attached_collision_objects]!=['right_d435_bracket_envelope']):
            raise RuntimeError('geometry_readback_changed')
        return values
    start=time.perf_counter()
    worker.apply(scene)
    applied=time.perf_counter()
    values=read()
    checked=time.perf_counter()
    state=scene.robot_state
    result=worker.validity(state)
    valid=time.perf_counter()
    goal=deepcopy(state)
    goal.joint_state.position[list(goal.joint_state.name).index(NAMES[-1])] += .02
    plan=worker.plan(state,goal)
    planned=time.perf_counter()
    read()
    observed=deepcopy(state)
    root=Path(__file__).resolve().parents[3]
    pose=json.loads((root/'config/observation_poses/default.json').read_text())
    taught=json.loads((root/pose['record']).read_text())
    for name,value in zip(taught['joint_names'],taught['positions'],strict=True):
        observed.joint_state.position[list(observed.joint_state.name).index(name)]=value
    other=deepcopy(observed)
    other.joint_state.position[list(other.joint_state.name).index(NAMES[-1])] += .02
    now=time.perf_counter()
    second=worker.plan(observed,other)
    seconds=time.perf_counter()-now
    read()
    report=dict(version=proposal['version'],world=values,bracket_present=True,
        scope='isolated domain 73, historical joints, synthetic joint7 +0.02 rad, no execution',
        apply_s=applied-start,read_s=checked-applied,validity_s=valid-checked,plan_and_checks_s=planned-valid,
        state=result,plan=plan,taught_test=second,taught_plan_s=seconds)
    (out/'moveit.json').write_text(json.dumps(report,indent=2))
    print(result['valid'],plan.get('path_validated'),plan.get('failure_type'),second.get('path_validated'))


if __name__=='__main__':
    checker=Checker()
    try:
        check(Path(sys.argv[1]),checker)
    finally:
        checker.node.destroy_node()
        rclpy.shutdown()
