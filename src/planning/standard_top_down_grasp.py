"""Measured-geometry top-down target generation; no robot control or IK claims."""
from __future__ import annotations

from itertools import product
import math

import numpy as np

from planning.grasp_center_alignment import desired_tcp_pose_for_grasp
from planning.grasp_frames import tool_rotation


def vector(value, size, name):
    array = np.asarray(value, dtype=float)
    if array.shape != (size,) or not np.isfinite(array).all():
        raise ValueError(f'{name}: require {size} finite measured values')
    return array


def bounds(value, size, name):
    array = np.asarray(value, dtype=float)
    if array.shape != (size, 2) or not np.isfinite(array).all() or np.any(array[:,0] >= array[:,1]):
        raise ValueError(f'{name}: require finite [min,max] bounds')
    return array


def fixed_rotation(approach, closing, yaw_deg):
    a = vector(approach, 3, 'approach_axis_tcp')
    c = vector(closing, 3, 'closing_axis_tcp')
    if min(np.linalg.norm(a), np.linalg.norm(c)) < 1e-9:
        raise ValueError('Tool axes must be nonzero')
    a, c = a/np.linalg.norm(a), c/np.linalg.norm(c)
    if abs(a @ c) > 1e-6:
        raise ValueError('Tool approach and closing axes must be perpendicular')
    if not math.isfinite(yaw_deg):
        raise ValueError('Invalid fixed yaw')
    angle = math.radians(yaw_deg)
    world_a = np.array([0.,0.,-1.])
    world_c = np.array([math.cos(angle),math.sin(angle),0.])
    return tool_rotation(world_a, world_c, a, c)


def generate_template(cfg):
    required = ['table_z_m','block_center_xy_m','table_bounds_xy_m','table_thickness_m',
                'tcp_to_contact_center_m','contact_center_measurement_note',
                'tool_bounds_tcp_m','workspace_bounds_base_m']
    missing = [k for k in required if cfg.get(k) is None or cfg.get(k) == '']
    if missing:
        raise ValueError('Missing measured inputs: '+', '.join(missing))
    xy = vector(cfg['block_center_xy_m'], 2, 'block center')
    offset = vector(cfg['tcp_to_contact_center_m'], 3, 'contact offset')
    table_bounds = bounds(cfg['table_bounds_xy_m'], 2, 'table bounds')
    tool = bounds(cfg['tool_bounds_tcp_m'], 3, 'tool envelope')
    workspace = bounds(cfg['workspace_bounds_base_m'], 3, 'workspace')
    table_z = float(cfg['table_z_m'])
    size = float(cfg['block_size_m'])
    thickness = float(cfg['table_thickness_m'])
    margin = float(cfg['minimum_table_clearance_m'])
    spacing = float(cfg['descent_waypoint_spacing_m'])
    heights = {k:float(cfg[f'{k}_contact_height_above_table_m']) for k in ('observation','pregrasp','lift')}
    if not all(math.isfinite(v) for v in [table_z,size,thickness,margin,spacing,*heights.values()]):
        raise ValueError('Nonfinite geometry')
    if not (abs(size-.05)<1e-9 and thickness>0 and margin>0 and 0<spacing<=.01):
        raise ValueError('Require 50mm cube, positive thickness/clearance and <=10mm subdivision')
    if not (heights['observation']>heights['pregrasp']>size and heights['lift']>size):
        raise ValueError('Observation/pregrasp/lift must clear the cube top')
    if np.any(xy-size/2 < table_bounds[:,0]) or np.any(xy+size/2 > table_bounds[:,1]):
        raise ValueError('Cube footprint is outside specified tabletop')
    R = fixed_rotation(cfg['approach_axis_tcp'], cfg['closing_axis_tcp'], float(cfg['closing_axis_base_yaw_deg']))
    corners = np.array(list(product(*tool.tolist())))

    def pose(name, height):
        contact = np.r_[xy,table_z+height]
        T = desired_tcp_pose_for_grasp(contact,R,offset)
        envelope = corners @ R.T + T[:3,3]
        clearance = float(envelope[:,2].min()-table_z)
        if clearance < margin:
            raise ValueError(f'{name}: conservative full-tool table clearance {clearance:.4f}m < {margin:.4f}m')
        if np.any(T[:3,3]<workspace[:,0]) or np.any(T[:3,3]>workspace[:,1]):
            raise ValueError(f'{name}: TCP outside configured workspace')
        return {'name':name,'tcp_matrix':T.tolist(),'contact_center_base_m':contact.tolist(),
                'tool_table_clearance_m':clearance,'command_semantics':'absolute TCP pose in base'}

    keys = {k:pose(k,h) for k,h in heights.items()}
    keys['grasp'] = pose('grasp',size/2)
    def segment(start,end):
        h0, h1 = start['contact_center_base_m'][2],end['contact_center_base_m'][2]
        n = max(1,math.ceil(abs(h1-h0)/spacing))
        return [pose(f"{start['name']}_to_{end['name']}_{i}",float(z-table_z))
                for i,z in enumerate(np.linspace(h0,h1,n+1))]
    return {'schema_version':1,'template_type':'standard_top_down_grasp_candidate',
        'base_frame':cfg['base_frame'],'tcp_link':cfg['tcp_link'], 'key_poses':keys,
        'segments':{'observation_to_pregrasp':segment(keys['observation'],keys['pregrasp']),
                    'pregrasp_to_grasp':segment(keys['pregrasp'],keys['grasp']),
                    'grasp_to_lift':segment(keys['grasp'],keys['lift'])},
        'geometry_inputs':cfg,'orientation_fixed':True,'automatic_yaw':False,
        'validation':{'IK_checked':False,'RViz_reviewed':False,'full_robot_collision_checked':False,
                      'physical_orientation_checked':False,'physical_table_clearance_checked':False,
                      'safe_height_motion_verified':False,'centered_grasp_verified':False},
        'execution_authorized':False,
        'future_rebase_rule':'From fresh settled actual observation pose, add the stored base-frame translation offsets once; preserve verified orientation; replan and recheck swept volume.'}


def from_actual_observation(template, actual_tcp):
    """Generate future relative targets, never replay saved absolute joint goals."""
    actual = np.asarray(actual_tcp,dtype=float)
    nominal = np.array(template['key_poses']['observation']['tcp_matrix'])
    if actual.shape!=(4,4) or not np.isfinite(actual).all() or not np.allclose(actual[3],[0,0,0,1]):
        raise ValueError('Invalid actual observation transform')
    if not np.allclose(actual[:3,:3],nominal[:3,:3],atol=1e-4):
        raise ValueError('Actual orientation differs from fixed template; do not rebase descent')
    if abs(actual[2,3]-nominal[2,3])>1e-4:
        raise ValueError('Only XY observation correction is allowed')
    shift = actual[:3,3]-nominal[:3,3]
    workspace = np.array(template['geometry_inputs']['workspace_bounds_base_m'])
    table_bounds = np.array(template['geometry_inputs']['table_bounds_xy_m'])
    half = template['geometry_inputs']['block_size_m']/2
    center = np.array(template['key_poses']['grasp']['contact_center_base_m'])+shift
    if np.any(center[:2]-half<table_bounds[:,0]) or np.any(center[:2]+half>table_bounds[:,1]):
        raise ValueError('Rebased cube footprint leaves tabletop')
    result = {}
    for name, source in template['segments'].items():
        targets=[]
        for p in source:
            T=np.array(p['tcp_matrix']);T[:3,3]+=shift
            if np.any(T[:3,3]<workspace[:,0]) or np.any(T[:3,3]>workspace[:,1]):
                raise ValueError('Rebased target leaves workspace')
            targets.append(T.tolist())
        result[name]=targets
    return {'segments':result,'execution_authorized':False,
            'collision_and_physical_checks_required_again':True}
