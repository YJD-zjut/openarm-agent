"""Tool-independent grasp frames; no IK, controller or execution permissions.

Design reference: Google Robotics YamIk.make_grasp_pose / orthonormal_grasp_frame,
commit 0f640d8622c5d6335f068927d68a25958d0dda9a (Apache-2.0).
This module is an independent implementation for OpenArm's explicit tool axes.
"""
import numpy as np


def unit(value, name):
    v = np.asarray(value, dtype=float)
    if v.shape != (3,) or not np.isfinite(v).all() or np.linalg.norm(v) < 1e-9:
        raise ValueError('invalid_' + name)
    return v / np.linalg.norm(v)


def box_face_axes(surface):
    """Normals of the two opposing side-face pairs of the observed box.

    A square has discrete 90-degree symmetry, not arbitrary yaw symmetry.
    Contour-axis sign/order may change which equivalent face pair is named
    first; it must not make the contact pads diagonal to both pairs.
    """
    up = unit(surface['normal_base'], 'surface_normal')
    if up[2] < 0:
        up = -up
    major = np.asarray(surface['major_axis_base'], dtype=float)
    major = unit(major-up*(major @ up), 'object_face_axis')
    return up, major, unit(np.cross(up, major), 'object_face_axis')


def face_alignment(rotation, surface, closing_tcp):
    """Nominal plane relationship, not measured pad contact or accuracy."""
    _, major, minor = box_face_axes(surface)
    closing = unit(np.asarray(rotation) @ unit(closing_tcp, 'closing_tcp'), 'closing')
    axes = (major, minor)
    index = int(np.argmax([abs(closing @ axis) for axis in axes]))
    normal = axes[index] * (1 if closing @ axes[index] >= 0 else -1)
    return {'policy': 'opposing_box_faces_v2',
            'selected_face_pair_axis': 'major' if index == 0 else 'minor',
            'closing_axis_base': closing.tolist(),
            'selected_face_normal_base': normal.tolist(),
            'parallelism_error_deg': float(np.degrees(np.arctan2(
                np.linalg.norm(np.cross(closing, normal)), closing @ normal))),
            'physical_pad_geometry_verified': False,
            'meaning': 'Configured tool closing axis is the nominal pad normal; observed box axes are estimates, not independent contact metrology.'}


def tool_rotation(approach_base, closing_base, approach_tcp, closing_tcp):
    """Map actual tool approach/closing axes to an orthonormal world frame."""
    a, c = unit(approach_tcp, 'tool_approach'), unit(closing_tcp, 'tool_closing')
    if abs(a @ c) > 1e-6:
        raise ValueError('tool_axes_not_perpendicular')
    z = unit(approach_base, 'approach')
    y = unit(closing_base, 'closing')
    y = unit(y-z*(y @ z), 'closing_parallel_to_approach')
    return np.column_stack([y, np.cross(z, y), z]) @ np.column_stack([c, np.cross(a, c), a]).T


def contact_offset(config):
    """Keep a numerical offset separate from its provenance/verification."""
    info = config.get('contact_center', {})
    if not isinstance(info, dict):
        raise ValueError('invalid_contact_center_metadata')
    value = info.get('translation_tcp_m', config.get('tcp_to_contact_center_m'))
    if value is None:
        return None, {'source': 'missing', 'verified': False}
    offset = np.asarray(value, dtype=float)
    if offset.shape != (3,) or not np.isfinite(offset).all():
        raise ValueError('invalid_contact_center_offset')
    source = info.get('source', 'legacy_unspecified')
    if source not in ('urdf_derived', 'physical_measurement', 'independent_validation', 'legacy_unspecified'):
        raise ValueError('unknown_contact_center_source')
    # A boolean alone cannot promote a theory/legacy value to measured geometry.
    verified = (info.get('verified') is True and bool(info.get('evidence'))
                and source in ('physical_measurement', 'independent_validation'))
    return offset, {'source': source, 'verified': verified,
                    'evidence': info.get('evidence'), 'translation_tcp_m': offset.tolist()}


def topdown_candidates(surface, config, current_tcp):
    """Generate nominal contact/TCP poses; all remain non-executable previews.

    surface height is distinct from physical finger contact height. Unknown
    offsets never silently become zero; in that case only contact poses exist.
    """
    top = np.asarray(surface['top_center_base_m'], float)
    if top.shape != (3,) or not np.isfinite(top).all():
        raise ValueError('invalid_top_center')
    up = unit(surface['normal_base'], 'surface_normal')
    if up[2] < 0:
        up = -up
    height = float(config['object_height_m'])
    depth = float(config.get('contact_depth_below_top_m', height/2))
    pre = float(config['pregrasp_clearance_above_top_m'])
    lift = float(config['lift_distance_m'])
    if not np.isfinite([height, depth, pre, lift]).all() or not 0 < depth < height or min(pre, lift) <= 0:
        raise ValueError('invalid_contact_or_stage_heights')
    now = np.asarray(current_tcp, float)
    if (now.shape != (4,4) or not np.isfinite(now).all()
            or not np.allclose(now[3],[0,0,0,1])
            or not np.allclose(now[:3,:3].T@now[:3,:3], np.eye(3), atol=1e-6)
            or not np.isclose(np.linalg.det(now[:3,:3]),1)):
        raise ValueError('invalid_current_tcp')
    approach, closing = config['approach_axis_tcp'], config['closing_axis_tcp']
    # Face normals define ALL box grasp yaw variants. Current yaw is used only
    # to rank these valid face-aligned alternatives, never to rotate their pads
    # away from the selected opposing faces of a square block.
    up, direction, _ = box_face_axes(surface)
    offset, provenance = contact_offset(config)
    center = top-up*depth
    candidates = []
    for yaw in (0,90,180,270):
        angle = np.radians(yaw)
        close = direction*np.cos(angle)+np.cross(up,direction)*np.sin(angle)
        rotation = tool_rotation(-up, close, approach, closing)
        poses, contacts = {}, {}
        for name, point in [('pregrasp', top+up*pre), ('grasp', center), ('lift', center+up*lift)]:
            contacts[name] = point.tolist()
            if offset is not None:
                t = np.eye(4);t[:3,:3] = rotation;t[:3,3] = point-rotation@offset
                poses[name] = t.tolist()
        # Project the observed footprint and declared dimensions conservatively;
        # a partly visible contour must not shrink the known object width.
        footprint = np.asarray(surface['footprint_base_m'], float)
        width = float(np.ptp(footprint @ close))
        dimensions = config.get('object_dimensions_m')
        if dimensions is not None:
            dims = np.asarray(dimensions, float)
            if dims.shape != (3,) or not np.isfinite(dims).all() or np.any(dims <= 0):
                raise ValueError('invalid_object_dimensions')
            major = unit(surface['major_axis_base'], 'object_major_axis')
            minor = unit(np.cross(up,major), 'object_minor_axis')
            declared_width = abs(close@major)*dims[0]+abs(close@minor)*dims[1]
            width = max(width, float(declared_width))
        gap = config.get('actual_inner_opening_m')
        uncertainty = config.get('horizontal_placement_uncertainty_m')
        margin = config.get('minimum_jaw_clearance_m')
        clearance = None
        if all(v is not None for v in (gap, uncertainty, margin)):
            if not np.isfinite([gap, uncertainty, margin]).all() or gap <= 0 or min(uncertainty, margin) < 0:
                raise ValueError('invalid_jaw_clearance')
            clearance = (gap-width)/2-uncertainty
        change = now[:3,:3].T @ rotation
        score = float(np.arccos(np.clip((np.trace(change)-1)/2,-1,1)))
        candidates.append({'yaw_variant_deg': yaw, 'rotation_base_tcp': rotation.tolist(),
                           'yaw_reference': 'observed_box_side_face_axes',
                           'face_alignment': face_alignment(rotation, surface, closing),
                           'contact_centers_base_m': contacts, 'key_tcp_poses': poses or None,
                           'object_width_m': width, 'jaw_clearance_per_side_m': clearance,
                           'opening_check': 'unknown' if clearance is None else ('pass' if clearance >= margin else 'fail'),
                           'rotation_change_rad': score, 'path_status': 'not_checked',
                           'execution_authorized': False})
    return sorted(candidates, key=lambda c:c['rotation_change_rad']), provenance


def grasp_candidates(surface, config, current_tcp, mode='auto'):
    """Box parallel-jaw approach families. Candidates never grant execution.

    Side/oblique contacts assume declared box extent below the measured top;
    hidden faces and swept volumes still require the existing scene checks.
    """
    if mode == 'top_down':
        rows, source = topdown_candidates(surface, config, current_tcp)
        for row in rows:
            row.update(strategy='top_down', approach_tilt_deg=0.,
                       approach_axis_base=unit(-np.asarray(surface['normal_base']), 'approach').tolist())
        return rows, source
    if mode not in ('auto','side','oblique'):
        raise ValueError('grasp_mode_not_implemented')
    # Reuse tool-frame, provenance, stage-height and current-pose validation.
    top_rows, source = topdown_candidates(surface, config, current_tcp)
    top=np.asarray(surface['top_center_base_m'],float)
    up=unit(surface['normal_base'],'normal')
    if up[2]<0:up=-up
    major=unit(np.asarray(surface['major_axis_base'])-up*(np.asarray(surface['major_axis_base'])@up),'major')
    minor=unit(np.cross(up,major),'minor')
    height=float(config['object_height_m']);depth=float(config.get('contact_depth_below_top_m',height/2))
    dims=np.asarray(config.get('object_dimensions_m',[surface['length_m'],surface['width_m'],height]),float)
    if dims.shape!=(3,) or not np.isfinite(dims).all() or np.any(dims<=0) or not np.isclose(dims[2],height):
        raise ValueError('invalid_object_dimensions')
    footprint=np.asarray(surface['footprint_base_m'],float)
    vertices=np.r_[footprint,footprint-up*height]
    center=top-up*depth
    offset,_=contact_offset(config);now=np.asarray(current_tcp,float)
    gap=config.get('actual_inner_opening_m');margin=config.get('minimum_jaw_clearance_m');uncertainty=config.get('horizontal_placement_uncertainty_m')
    clearance=float(config.get('pregrasp_standoff_m',config['pregrasp_clearance_above_top_m']))
    if not np.isfinite(clearance) or clearance<=0:raise ValueError('invalid_pregrasp_standoff')
    rows=[]
    if mode=='auto':
        rows,_=grasp_candidates(surface,config,current_tcp,'top_down')
    tilts=(90.,) if mode=='side' else (30.,45.,60.) if mode=='oblique' else (30.,45.,60.,90.)
    for tilt in tilts:
        for azimuth in (0.,90.,180.,270.):
            h=major*np.cos(np.deg2rad(azimuth))+minor*np.sin(np.deg2rad(azimuth))
            a=unit(-up*np.cos(np.deg2rad(tilt))+h*np.sin(np.deg2rad(tilt)),'approach')
            # Close on opposite side faces along the horizontal tangent. Both
            # tool rolls are retained: wrist/bracket accessibility may differ.
            for roll in (0.,180.):
                close=unit(np.cross(up,h),'closing')*(1 if roll==0 else -1)
                rotation=tool_rotation(a,close,config['approach_axis_tcp'],config['closing_axis_tcp'])
                half_extent=max(float(np.max((vertices-center)@a)),float(np.max((center-vertices)@a)))
                declared_extent=(abs(a@major)*dims[0]+abs(a@minor)*dims[1]+abs(a@up)*height)/2
                distance=max(half_extent,declared_extent)+clearance
                contacts={'pregrasp':(center-a*distance).tolist(),'grasp':center.tolist(),
                          'lift':(center+up*float(config['lift_distance_m'])).tolist()}
                poses={}
                if offset is not None:
                    for name,point in contacts.items():
                        t=np.eye(4);t[:3,:3]=rotation;t[:3,3]=np.asarray(point)-rotation@offset;poses[name]=t.tolist()
                width=max(float(np.ptp(vertices@close)),float(abs(close@major)*dims[0]+abs(close@minor)*dims[1]+abs(close@up)*height))
                jaw=None if any(x is None for x in (gap,margin,uncertainty)) else (gap-width)/2-uncertainty
                score=float(np.arccos(np.clip((np.trace(now[:3,:3].T@rotation)-1)/2,-1,1)))
                rows.append({'strategy':'side' if tilt==90 else 'oblique','approach_tilt_deg':tilt,
                    'approach_azimuth_deg':azimuth,'tool_roll_deg':roll,'approach_axis_base':a.tolist(),
                    'rotation_base_tcp':rotation.tolist(),'contact_centers_base_m':contacts,
                    'key_tcp_poses':poses or None,'object_width_m':width,
                    'jaw_clearance_per_side_m':jaw,'opening_check':'unknown' if jaw is None else 'pass' if jaw>=margin else 'fail',
                    'rotation_change_rad':score,'path_status':'not_checked','execution_authorized':False,
                    'face_alignment':face_alignment(rotation,surface,config['closing_axis_tcp']),
                    'geometry_assumptions':['opposing side faces inferred from declared box dimensions',
                        'contact height below observed top uses configured contact depth'],
                    'required_checks':['IK for all stages','table and full tool swept volume','opposing contact region evidence','actual opening']})
    return sorted(rows,key=lambda x:x['rotation_change_rad']),source


def screen_grasp_candidates(candidates, *, solve_ik, check_path):
    """Inject existing IK/path services without adding another motion planner.

    Each phase is checked in sequence with the preceding IK result as seed.
    A passed screening is a planning result, never execution authorization.
    """
    from copy import deepcopy
    results=[]
    for original in candidates:
        row=deepcopy(original);row['execution_authorized']=False
        row['screening']={'passed':False,'phases':[]}
        if row.get('opening_check')!='pass':
            row['screening']['reason']='actual_opening_not_confirmed';results.append(row);continue
        if not row.get('key_tcp_poses'):
            row['screening']['reason']='tcp_contact_transform_missing';results.append(row);continue
        seed=None
        try:
            for phase in ('pregrasp','grasp','lift'):
                ik=solve_ik(row['key_tcp_poses'][phase],seed=seed)
                if not isinstance(ik,dict) or ik.get('success') is not True:
                    raise ValueError(phase+'_ik_failed')
                q=np.asarray(ik.get('joints'),float)
                if q.shape!=(7,) or not np.isfinite(q).all():raise ValueError(phase+'_invalid_ik')
                path=check_path(phase=phase,seed=seed,goal_joints=q.tolist(),candidate=row)
                if not isinstance(path,dict) or path.get('collision_free') is not True or path.get('success') is not True:
                    raise ValueError(phase+'_path_not_validated')
                row['screening']['phases'].append({'phase':phase,'ik':ik,'path':path})
                seed=q.tolist()
            row['screening']['passed']=True;row['path_status']='screened_all_stages'
        except (ValueError,TypeError,KeyError) as error:
            row['screening']['reason']=str(error)
        results.append(row)
    return results
