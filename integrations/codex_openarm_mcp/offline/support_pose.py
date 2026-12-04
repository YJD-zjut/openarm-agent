"""Offline candidate only: explicit support hypothesis, original estimate immutable."""
from copy import deepcopy
from itertools import product
import numpy as np
from scipy.spatial.transform import Rotation


def compare_observed_support(surface, image, depth, metadata, transform, target_box, table_box, *, revision, reason, target_top_polygon_px=None):
    """Reuse original surface fitter on explicit same-frame target/table regions."""
    import cv2
    from planning.object_grasp import mask_surface
    height, width = depth.shape
    def region(box):
        x1, y1, x2, y2 = np.rint(np.asarray(box) * [width, height, width, height] / 1000).astype(int)
        mask = np.zeros(depth.shape, np.uint8)
        mask[y1:y2, x1:x2] = 1
        return mask
    foreground = region(target_box)
    table_mask = region(table_box)
    # The model must identify a separate visible patch of support, not the cube.
    table_mask[foreground > 0] = 0
    try:
        _, table_point, table_normal, table_fit = mask_surface(table_mask, depth, metadata, transform)
    except ValueError as error:raise ValueError('support_table_fit: '+str(error)) from error
    n = transform[:3, :3] @ table_normal
    n *= 1 if n[2] > 0 else -1
    point = transform[:3, :3] @ table_point + transform[:3, 3]
    plane = {'normal': n.tolist(), 'offset_d': float(-n @ point),
             'source': 'same_frame_original_mask_surface', 'revision': revision, 'fit': table_fit}
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    red = (((hsv[:, :, 0] <= 12) | (hsv[:, :, 0] >= 170)) & (hsv[:, :, 1] >= 90)).astype(np.uint8)
    target_mask=red*foreground
    target_mask_source='whole_red_target_roi'
    if target_top_polygon_px is not None:
        polygon=np.asarray(target_top_polygon_px,float)
        if polygon.shape!=(4,2) or not np.isfinite(polygon).all():raise ValueError('invalid_existing_top_polygon')
        target_mask=cv2.fillConvexPoly(np.zeros(depth.shape,np.uint8),np.rint(polygon).astype(np.int32),1)*foreground
        target_mask_source='same_preview_existing_recovered_top_polygon'
    try:
        supported, target_point, target_normal, _ = mask_surface(target_mask, depth, metadata, transform)
    except ValueError as error:raise ValueError('support_target_fit: '+str(error)) from error
    yy, xx = np.nonzero(supported & red & np.isfinite(depth) & (depth > 0))
    intr = metadata['intrinsics']; correction = metadata['depth_from_color']
    rays = np.c_[(xx-intr['ppx'])/intr['fx'], (yy-intr['ppy'])/intr['fy'], np.ones(len(xx))]
    z = (depth[yy, xx]-correction['z_translation_m'])/(rays @ np.asarray(correction['z_row']))
    cloud = rays*z[:, None]
    keep = abs((cloud-target_point) @ target_normal) < .002
    points = cloud[keep] @ transform[:3, :3].T + transform[:3, 3]
    result = generate_support_candidate(surface, points, plane, support_evidence={
        'resting_on_table': True, 'source': 'Codex visual relation assessment plus same-frame table/target depth fits',
        'reason': reason, 'revision': revision, 'independently_verified': False})
    result.update(target_depth_mask_source=target_mask_source,same_frame_table_plane=plane, table_region_1000=table_box,
                  target_point_count=len(points), policy_scope='isolated_planning_candidate_only')
    return result


def generate_support_candidate(surface, points, plane, *, support_evidence):
    from perception.cube50_pose import estimate_tabletop_cube50, estimate_top_square_orientation, upward_table_plane
    original=deepcopy(surface)
    report={'accepted':False,'original_surface':original,'support_surface':None,
            'execution_authorized':False,'policy_scope':'offline_candidate_only',
            'assumption':'Rigid nominal50mm cube rests flat on the identified support plane.',
            'rejection_reasons':[]}
    if support_evidence.get('resting_on_table') is not True or not support_evidence.get('source'):
        report['rejection_reasons'].append('support_relation_unestablished');return report
    try:
        cloud=np.asarray(points,float)
        n,d=upward_table_plane(plane['normal'],plane['offset_d'])
        # Reuse original estimator and its existing count/height/size checks.
        fit=estimate_tabletop_cube50(cloud,n,d)
        axes,yaw_uncertainty,quality=estimate_top_square_orientation(cloud,n,d)
        unconstrained_center=np.array(fit.center_base_xyz)
        # The existing estimator uses coordinate-wise medians; these need not
        # lie exactly on an oblique plane. Enforce the declared support equation
        # along its normal, preserving BOTH in-plane coordinates, not base Z.
        center=unconstrained_center+n*(.025-(unconstrained_center@n+d))
        major=axes[:,0]
        # Resolve square 90deg ambiguity using the observed major direction.
        old_major=np.array(surface['major_axis_base']);options=[axes[:,0],axes[:,1],-axes[:,0],-axes[:,1]]
        major=max(options,key=lambda a:float(a@old_major));minor=np.cross(n,major)
        top=center+.025*n
        old_center=np.array(surface['top_center_base_m'])-.025*np.array(surface['normal_base'])
        old_r=np.c_[old_major,np.cross(surface['normal_base'],old_major),surface['normal_base']]
        new_r=np.c_[major,minor,n]
        original_top_res=(cloud-np.array(surface['top_center_base_m']))@np.array(surface['normal_base'])
        constrained_top_res=(cloud-top)@n
        local_raw=(cloud-old_center)@old_r
        local_support=(cloud-center)@new_r
        def surface_distance(local):
            q=abs(local)-.025
            return np.linalg.norm(np.maximum(q,0),axis=1)+np.minimum(np.max(q,axis=1),0)
        raw_distance=surface_distance(local_raw);support_distance=surface_distance(local_support)
        report['metrics']={'original_box_surface_rms_mm':float(np.sqrt(np.mean(raw_distance**2))*1000),
            'support_box_surface_rms_mm':float(np.sqrt(np.mean(support_distance**2))*1000),'original_top_plane_rms_mm':float(np.sqrt(np.mean(original_top_res**2))*1000),
            'support_top_plane_rms_mm':float(np.sqrt(np.mean(constrained_top_res**2))*1000),
            'support_top_abs_p95_mm':float(np.percentile(abs(constrained_top_res),95)*1000),
            'translation_delta_mm':((center-old_center)*1000).tolist(),
            'translation_norm_mm':float(np.linalg.norm(center-old_center)*1000),
            'rotation_delta_deg':float(Rotation.from_matrix(old_r.T@new_r).magnitude()*180/np.pi),
            'existing_estimator_center_support_residual_mm':float((unconstrained_center@n+d-.025)*1000),
            'yaw_uncertainty_deg':yaw_uncertainty,'existing_cube_fit':fit.quality,'existing_yaw_fit':quality}
        # Existing cube orientation fitter uses nominal top band [-8,+14]mm.
        # Apply this same band to robust residual evidence; offline rejection,
        # never a live gate or a collision tolerance.
        lo,hi=np.percentile(constrained_top_res,[5,95])
        if lo < -.008 or hi > .014:
            report['rejection_reasons'].append('support_pose_conflicts_with_existing_top_height_band');return report
        constrained=deepcopy(surface)
        constrained.update(top_center_base_m=top.tolist(),normal_base=n.tolist(),major_axis_base=major.tolist(),
            footprint_base_m=[(top+i*.025*major+j*.025*minor).tolist() for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]],length_m=.05,width_m=.05,
            support_constraint=True,table_plane={'normal':n.tolist(),'offset_d':d})
        vertices=np.array([[i,j,-.025] for i,j in product([-.025,.025],repeat=2)])@new_r.T+center
        report.update(accepted=True,support_surface=constrained,
            support_bottom_min_signed_mm=float(np.min(vertices@n+d)*1000),
            support_bottom_max_signed_mm=float(np.max(vertices@n+d)*1000))
        report['support_evidence']=deepcopy(support_evidence)
    except (ValueError,KeyError,TypeError,np.linalg.LinAlgError) as error:
        report['rejection_reasons'].append(str(error))
    return report
