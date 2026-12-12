"""Read-only planar contact hypotheses from one bound measurement."""
import cv2
import numpy as np
from planning.object_grasp import mask_surface, contour_surface
from planning.grasp_frames import grasp_candidates
from scene.target_box import box_from_top


def tool_config():
    # Same right-hand URDF and staging distances as the commissioned preview.
    return dict(base_frame='openarm_body_link0', pregrasp_clearance_above_top_m=.055,
                lift_distance_m=.105, approach_axis_tcp=[0,0,1], closing_axis_tcp=[0,1,0],
                contact_center=dict(translation_tcp_m=[0,0,.0134202646484],
                                    source='urdf_derived', verified=False))


def fit_target(view, mask):
    source = view.source
    if source['frame'] != 'openarm_body_link0':
        raise ValueError('base_transform_required')
    camera = np.asarray(source['T_base_camera'])
    hull, point, normal, evidence = mask_surface(mask,view.raw_depth,source['rgbd'],camera)
    surface = contour_surface(hull,point,normal,source['rgbd'],camera)
    plane,_ = view.support(exclude=mask)
    up = np.asarray(surface['normal_base'])
    support = np.asarray(plane['normal'])
    alignment = float(up @ support)
    if alignment < np.cos(np.deg2rad(20)):
        raise ValueError('top_support_normals_inconsistent')
    corners = np.asarray(surface['footprint_base_m'])
    heights = (corners-plane['origin_m']) @ support / alignment
    if not np.isfinite(heights).all() or heights.min() <= .006:
        raise ValueError('top_indistinguishable_from_support')
    # Require local evidence around the silhouette, not just a distant dominant plane.
    ring = cv2.dilate(mask.astype('uint8'),np.ones((25,25),'uint8')).astype(bool) & ~mask
    nearby = view.xyz[ring & view.valid]
    count = int((abs((nearby-plane['origin_m']) @ support)<.006).sum())
    if count < 20:
        raise ValueError('local_support_unobserved')
    dims = [surface['length_m'],surface['width_m'],float(heights.mean())]
    evidence.update(local_support_samples=count, corner_heights_m=heights.tolist(),
                    top_support_cosine=alignment)
    return surface, dims, evidence, plane


def preview(view, mask, row):
    result = dict(source=view.source, measurement_id=row['measurement_id'],object_id=row['object_id'],
                  status='insufficient_evidence', candidates=[], planning_authority=False,
                  execution_authorized=False, path_status='not_checked',
                  assumptions=['planar_top','rests_on_dominant_plane','rectangular_envelope'],
                  blockers=['hidden_faces_unknown','jaw_clearance_unknown','unverified_extrinsics',
                            'unverified_contact_center','no_path_or_collision_check'])
    try:
        surface,dims,evidence,plane = fit_target(view,mask)
        box = box_from_top(surface,dims,object_id='shadow_'+row['measurement_id'],
                           frame=view.source['frame'])
        result.update(surface=surface, support=plane, fit=evidence, box_hypothesis=box,
                      complete_dimensions_verified=False,status='geometry_only')
        tcp = view.source['T_base_tcp']
        if tcp is None:
            result['blockers'].append('paired_tcp_required')
            return result
        config = dict(tool_config(),object_height_m=dims[2],object_dimensions_m=dims)
        candidates, provenance = grasp_candidates(surface,config,tcp,'top_down')
        result.update(status='preview',candidates=candidates,contact_center_provenance=provenance)
    except (ValueError, np.linalg.LinAlgError, cv2.error) as exc:
        result['blockers'].append(str(exc)[:160])
    return result
