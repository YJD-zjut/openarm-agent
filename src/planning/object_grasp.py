"""Coarse target -> surface geometry -> tool-aware grasp PREVIEW.

No motion imports. Red-cube recovery is reused, while a depth-supported mask
entry accepts other planar box surfaces without a colour or 50mm assumption.
Google's pinned ray_plane_contour_pose is used for metric contour geometry.
"""
import cv2
import numpy as np

from perception.sparse_cube_top import recover_top
from planning.grasp_frames import unit, grasp_candidates
from third_party.google_robotics.rgb_localization import ray_plane_contour_pose


def transform(value):
    t = np.asarray(value, float)
    if (t.shape != (4,4) or not np.isfinite(t).all()
            or not np.allclose(t[3], [0,0,0,1])
            or not np.allclose(t[:3,:3].T@t[:3,:3], np.eye(3), atol=1e-6)
            or not np.isclose(np.linalg.det(t[:3,:3]),1)):
        raise ValueError('invalid_camera_to_base')
    return t


def validate_rgbd(image, depth, rgbd):
    intr = rgbd['intrinsics']
    if (depth.shape != (intr['height'], intr['width']) or image.shape[:2] != depth.shape
            or not np.isfinite([intr['fx'],intr['fy']]).all() or min(intr['fx'],intr['fy']) <= 0
            or np.any(intr['coeffs'])):
        raise ValueError('invalid_or_unsupported_rgbd_intrinsics')
    if (rgbd['color_timestamp_domain'] != rgbd['depth_timestamp_domain']
            or not np.isfinite([rgbd['color_timestamp_ms'],rgbd['depth_timestamp_ms']]).all()
            or abs(rgbd['color_timestamp_ms']-rgbd['depth_timestamp_ms']) > 25):
        raise ValueError('rgbd_timestamps_inconsistent')


def mask_surface(mask, depth, rgbd, base_camera):
    """Fit depth-supported near-horizontal surface within a selected foreground.

    RGB appearance is supplied by a segmenter, not inferred from a class name.
    Vertical side-face support is rejected before selecting a contour.
    """
    mask = np.asarray(mask)
    if mask.shape != depth.shape or not np.isfinite(mask).all():
        raise ValueError('invalid_surface_mask')
    mask = mask > 0
    yy,xx = np.nonzero(mask & np.isfinite(depth) & (depth > 0))
    if len(xx) < 120:
        raise ValueError('insufficient_surface_depth')
    intr = rgbd['intrinsics'];g = rgbd['depth_from_color']
    rays = np.c_[(xx-intr['ppx'])/intr['fx'],(yy-intr['ppy'])/intr['fy'],np.ones(len(xx))]
    scale = rays @ np.asarray(g['z_row'])
    if np.any(scale <= .01):
        raise ValueError('invalid_depth_from_color')
    cloud = rays*((depth[yy,xx]-g['z_translation_m'])/scale)[:,None]
    if not np.isfinite(cloud).all() or np.any(cloud[:,2] <= 0):
        raise ValueError('invalid_surface_depth')
    rng = np.random.default_rng(0)
    sample = cloud[rng.choice(len(cloud), min(6000,len(cloud)), replace=False)]
    best = None
    for _ in range(96):
        pts = sample[rng.choice(len(sample),3,replace=False)]
        normal = np.cross(pts[1]-pts[0],pts[2]-pts[0])
        if np.linalg.norm(normal) < 1e-9:
            continue
        normal /= np.linalg.norm(normal)
        # Same top-plane angular criterion as the existing red-cube recoverer.
        if abs(base_camera[2,:3] @ normal) < np.cos(np.deg2rad(20)):
            continue
        keep = abs((sample-pts[0])@normal) < .002
        if best is None or keep.sum() > best[0]:
            best = (keep.sum(),normal,pts[0])
    if best is None:
        raise ValueError('no_horizontal_target_surface')
    _,normal,point = best
    keep = abs((cloud-point)@normal) < .002
    if keep.sum() < 100 or keep.mean() < .45:
        raise ValueError('insufficient_plane_inliers')
    q = cloud[keep];point = q.mean(0)
    normal = np.linalg.svd(q-point,full_matrices=False)[2][-1]
    if abs(base_camera[2,:3] @ normal) < np.cos(np.deg2rad(20)):
        raise ValueError('surface_normal_not_top')
    support = np.c_[xx[keep],yy[keep]].astype(np.float32)
    hull = cv2.convexHull(support)
    area = float(cv2.contourArea(hull))
    center = np.column_stack(np.nonzero(mask)[::-1]).mean(0)
    if area/max(1,int(mask.sum())) < .25 or cv2.pointPolygonTest(hull,tuple(map(float,center)),False) < 0:
        raise ValueError('surface_depth_support_too_local')
    contour_mask = cv2.fillConvexPoly(np.zeros(depth.shape,np.uint8),hull.astype(np.int32),1)
    return contour_mask,point,normal,{'valid_points':len(cloud),'inliers':int(keep.sum()),
        'inlier_fraction':float(keep.mean()),'valid_depth_fraction':float(len(cloud)/max(1,mask.sum())),
        'support_area_fraction':area/max(1,int(mask.sum())), 'center_inside_support_hull':True,
        'rms_mm':float(np.std((q-point)@normal)*1000)}


def contour_surface(mask, point_camera, normal_camera, rgbd, base_camera):
    """Adapt Google's horizontal-plane routine to an arbitrary measured plane."""
    up = unit(base_camera[:3,:3]@normal_camera,'plane_normal')
    if up[2] < 0:up = -up
    point = base_camera[:3,:3]@point_camera+base_camera[:3,3]
    x = unit(np.array([1.,0.,0.])-up*up[0],'plane_x')
    base_plane = np.eye(4);base_plane[:3,:3] = np.c_[x,np.cross(up,x),up];base_plane[:3,3] = point
    plane_camera = np.linalg.inv(base_plane)@base_camera
    intr = rgbd['intrinsics'];k = np.array([[intr['fx'],0,intr['ppx']],[0,intr['fy'],intr['ppy']],[0,0,1]])
    result = ray_plane_contour_pose(mask,k,plane_camera,0.)
    if result is None:raise ValueError('target_contour_projection_failed')
    center = base_plane[:3,:3]@np.array([result['x_m'],result['y_m'],0.])+point
    major = base_plane[:3,:3]@np.array([np.cos(result['yaw_rad']),np.sin(result['yaw_rad']),0.])
    minor = np.cross(up,major)
    corners = [center+i*result['length_m']/2*major+j*result['width_m']/2*minor for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    # PCA axes are indeterminate for a square. Retain Google's metric estimate
    # as evidence, but use an oriented enclosing rectangle for the box footprint
    # so a 50mm square rotated 45deg is not mislabeled as a 70mm square.
    contours,_ = cv2.findContours((mask>0).astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    contour = max(contours,key=cv2.contourArea).reshape(-1,2)
    rays = np.c_[(contour[:,0]-intr['ppx'])/intr['fx'],(contour[:,1]-intr['ppy'])/intr['fy'],np.ones(len(contour))]
    directions = rays@plane_camera[:3,:3].T
    scale = -plane_camera[2,3]/directions[:,2]
    if np.any(scale<=0) or not np.isfinite(scale).all():raise ValueError('contour_behind_camera')
    plane_points = plane_camera[:3,3]+directions*scale[:,None]
    rect = cv2.minAreaRect(plane_points[:,:2].astype(np.float32))
    rect_points = cv2.boxPoints(rect)
    corners = np.c_[rect_points,np.zeros(4)]@base_plane[:3,:3].T+point
    rect_center = corners.mean(0)
    edge_vectors = np.roll(corners,-1,axis=0)-corners
    lengths = np.linalg.norm(edge_vectors,axis=1)
    index = int(np.argmax(lengths))
    major = unit(edge_vectors[index],'box_edge')
    rectangle_evidence = {'google_contour_center_base_m':center.tolist(),
        'rectangle_center_shift_m':float(np.linalg.norm(center-rect_center)),
        'support_area_to_rectangle_fraction':float(cv2.contourArea(plane_points[:,:2].astype(np.float32))/max(1e-12,rect[1][0]*rect[1][1])),
        'rectangular_completion_is_geometry_hypothesis':True,
        'all_four_corners_independently_observed':False}
    center = rect_center
    return {'top_center_base_m':center.tolist(),'normal_base':up.tolist(),
            'major_axis_base':major.tolist(),'anisotropy':result['anisotropy'],
            'length_m':float(max(lengths)),'width_m':float(min(lengths)),
            'footprint_base_m':np.asarray(corners).tolist(),
            'footprint_method':'enclosing_rectangle_in_measured_plane',
            'rectangle_evidence':rectangle_evidence}


def preview_object_grasp(image, depth, rgbd, selection, config, *, revision,
                         camera_to_base, current_tcp, geometry_verified=False,
                         surface_mask=None):
    """General selection contract, explicit supported profiles, no execution grant."""
    report = {'status':'observe','revision':revision,'execution_authorized':False,
              'geometry_verified':geometry_verified is True,'target_id':selection.get('target_id'),
              'candidates':[], 'blockers':[], 'path_status':'not_checked',
              'base_frame':config.get('base_frame')}
    try:
        if not revision:raise ValueError('observation_revision_missing')
        box = np.asarray(selection.get('bbox_1000'), float)
        if (box.shape != (4,) or not np.isfinite(box).all() or np.any(box < 0)
                or np.any(box > 1000) or np.any(box[:2] >= box[2:])):
            raise ValueError('invalid_target_bbox')
        if selection.get('grasp_mode') not in ('top_down','side','oblique','auto'):
            raise ValueError('grasp_mode_not_implemented')
        if selection.get('shape_hint') not in ('box','unknown'):
            raise ValueError('shape_geometry_not_implemented')
        validate_rgbd(image,depth,rgbd)
        base_camera = transform(camera_to_base)
        profile = config['perception_profile']
        recovery_attempts = []
        report['recovery_attempts'] = recovery_attempts
        surface = None
        if profile == 'red_cube_50mm':
            if selection['target_id'] not in config.get('profile_target_ids',[]):
                raise ValueError('object_profile_target_mismatch')
            if not np.isclose(config['object_height_m'],.05):
                raise ValueError('red_cube_profile_requires_50mm')
            try:
                face,_ = recover_top(image,depth,rgbd,selection['bbox_1000'],base_camera)
                if not face['size_consistent']:raise ValueError('recovered_cube_size_inconsistent')
                center_px = np.asarray(face['center_px'])
                normalized = center_px/np.array([image.shape[1],image.shape[0]])*1000
                if np.any(normalized < box[:2]) or np.any(normalized > box[2:]):
                    raise ValueError('recovered_surface_outside_selected_target')
                mask = cv2.fillConvexPoly(np.zeros(depth.shape,np.uint8),np.rint(face['polygon_px']).astype(np.int32),1)
                point,normal = np.asarray(face['center_camera_m']),np.asarray(face['normal_camera'])
                report['recovered_top'] = face
                evidence = {k:face[k] for k in ('inliers','inlier_fraction','support_area_fraction','valid_depth_fraction','rms_mm')}
                recovery_attempts.append({'method':'existing_quad_recovery','result':'candidate'})
            except ValueError as error:
                recovery_attempts.append({'method':'existing_quad_recovery','result':'rejected','reason':str(error)})
                # No corner labels required: foreground within the selected whole
                # object ROI -> measured near-horizontal plane -> support hull.
                hsv = cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
                foreground = (((hsv[:,:,0]<=12)|(hsv[:,:,0]>=170))&(hsv[:,:,1]>=90)).astype(np.uint8)
                roi = np.zeros(depth.shape,np.uint8)
                pixels = box*np.array([image.shape[1]-1,image.shape[0]-1]*2)/1000
                lo=np.floor(pixels[:2]).astype(int);hi=np.ceil(pixels[2:]).astype(int)
                roi[lo[1]:hi[1]+1,lo[0]:hi[0]+1]=1
                mask,point,normal,evidence = mask_surface(foreground*roi,depth,rgbd,base_camera)
                surface = contour_surface(mask,point,normal,rgbd,base_camera)
                # Reuse the existing cube profile's +/-13mm consistency range;
                # this is perception evidence, never an execution permission.
                if max(abs(surface['length_m']-.05),abs(surface['width_m']-.05)) > .013:
                    raise ValueError('depth_contour_cube_size_inconsistent')
                recovery_attempts.append({'method':'depth_supported_foreground_contour','result':'candidate'})
                report['automatic_surface_mask'] = True
        elif profile == 'surface_mask':
            if surface_mask is None:raise ValueError('foreground_mask_provider_missing')
            # The selected ROI remains binding, even for externally provided masks.
            box = np.asarray(selection['bbox_1000'],float)*np.array([image.shape[1]-1,image.shape[0]-1]*2)/1000
            roi = np.zeros(depth.shape,np.uint8);lo = np.floor(box[:2]).astype(int);hi = np.ceil(box[2:]).astype(int)
            roi[lo[1]:hi[1]+1,lo[0]:hi[0]+1] = 1
            mask,point,normal,evidence = mask_surface(np.asarray(surface_mask)*roi,depth,rgbd,base_camera)
        else:raise ValueError('perception_profile_not_implemented')
        if surface is None:surface = contour_surface(mask,point,normal,rgbd,base_camera)
        candidates,provenance = grasp_candidates(surface,config,current_tcp,selection['grasp_mode'])
        report.update(status='preview',surface=surface,depth_evidence=evidence,recovery_attempts=recovery_attempts,
                      contact_center_provenance=provenance,candidates=candidates,
                      method=profile+' -> depth-supported plane -> Google contour projection -> tool-frame poses')
        if not geometry_verified:report['blockers'].append('camera_to_base_geometry_unverified')
        if not provenance['verified']:report['blockers'].append('contact_center_not_independently_verified')
        if config.get('physical_jaw_geometry_verified') is not True:
            report['blockers'].append('physical_jaw_geometry_unverified')
        if not any(c['opening_check']=='pass' for c in candidates):report['blockers'].append('actual_jaw_opening_not_supported')
        report['blockers'].append('full_robot_path_and_finger_envelope_not_checked')
    except (ValueError,KeyError,TypeError,cv2.error,np.linalg.LinAlgError) as e:
        report.update(status='observe',reason=str(e))
    return report


def camera_evidence(previews, *, preferred=None, comparison_tolerance_m=None):
    """Select usable current evidence without requiring visibility in every camera.

    No averaging and no promotion to motion truth. Optional tolerance belongs to
    the caller's reviewed experiment configuration, never a new live default.
    """
    usable = {c:r for c,r in previews.items() if r.get('status')=='preview' and r.get('surface')}
    result = {'eligible_cameras':list(usable),'selected_camera':None,'execution_authorized':False,
              'cross_camera_status':'not_comparable','position_disagreements_m':[]}
    if not usable:return result
    result['selected_camera'] = preferred if preferred in usable else max(usable,key=lambda c:usable[c]['depth_evidence']['support_area_fraction'])
    values = list(usable.items())
    for i,(c,a) in enumerate(values):
        for d,b in values[i+1:]:
            # Same target and frame are necessary to compare, not evidence of calibration.
            if a.get('target_id') != b.get('target_id'):raise ValueError('cross_camera_target_mismatch')
            if not a.get('base_frame') or a.get('base_frame') != b.get('base_frame'):
                raise ValueError('cross_camera_frame_mismatch')
            delta = np.asarray(a['surface']['top_center_base_m'])-np.asarray(b['surface']['top_center_base_m'])
            result['position_disagreements_m'].append({'cameras':[c,d],'delta_base_m':delta.tolist(),'norm_m':float(np.linalg.norm(delta))})
    if result['position_disagreements_m']:
        result['cross_camera_status'] = 'reported_not_bounded'
        if comparison_tolerance_m is not None:
            if not np.isfinite(comparison_tolerance_m) or comparison_tolerance_m <= 0:raise ValueError('invalid_comparison_tolerance')
            result['cross_camera_status'] = 'consistent' if all(x['norm_m']<=comparison_tolerance_m for x in result['position_disagreements_m']) else 'inconsistent'
    return result
