"""Existing visual Agent's coarse-target preview adapter. No submit/motion API."""
from math import isfinite
import cv2
import numpy as np


def target_selection(answer):
    """Model selects an object ROI/strategy, not millimetre coordinates or corners."""
    box = answer.get('bbox_1000')
    if (not isinstance(box,list) or len(box)!=4
            or any(type(x) not in (int,float) or not isfinite(x) or not 0<=x<=1000 for x in box)
            or box[0]>=box[2] or box[1]>=box[3]):
        raise ValueError('invalid_target_bbox')
    shape = answer.get('shape_hint')
    mode = answer.get('grasp_mode')
    if shape not in ('box','cylinder','elongated','unknown'):
        raise ValueError('invalid_shape_hint')
    if mode not in ('top_down','side','oblique','auto','handle','undetermined'):
        raise ValueError('invalid_grasp_mode')
    return {'target_id':answer['target_id'],'bbox_1000':list(box),'shape_hint':shape,'grasp_mode':mode}


class GraspPreparer:
    """Reuse cached same-response RGB-D and the existing core geometry modules.

    camera_geometry(snapshot) must return explicit T_base_camera, verified and
    source fields. A valid numeric transform is not treated as calibrated truth.
    mask_provider is optional and only used by the generic surface-mask profile.
    """
    def __init__(self, config, camera_geometry, *, mask_provider=None):
        self.config = config
        self.camera_geometry = camera_geometry
        self.mask_provider = mask_provider

    def prepare(self, snapshot, selection):
        from planning.object_grasp import preview_object_grasp
        blocked = {'status':'observe','revision':snapshot.revision,'execution_authorized':False}
        try:
            camera = snapshot.camera_id
            meta = snapshot.robot_state['rgbd'][camera]
            if meta['snapshot_revision'] != snapshot.revision:
                raise ValueError('rgbd_snapshot_revision_mismatch')
            image = cv2.imdecode(np.frombuffer(snapshot.images[camera],np.uint8),cv2.IMREAD_COLOR)
            intr = meta['intrinsics']
            depth = np.frombuffer(snapshot.depth_images[camera],dtype='<f4').reshape(intr['height'],intr['width'])
            geometry = self.camera_geometry(snapshot)
            if not isinstance(geometry.get('source'),str) or not geometry['source']:
                raise ValueError('camera_transform_source_missing')
            current = snapshot.tcp_fk['T_base_tcp']
            mask = self.mask_provider(snapshot,selection) if self.mask_provider else None
            result = preview_object_grasp(image,depth,meta,selection,self.config,
                revision=snapshot.revision,camera_to_base=geometry['T_base_camera'],
                geometry_verified=geometry.get('verified') is True,current_tcp=current,surface_mask=mask)
            result.update(camera_id=camera,source_revision=meta['source_revision'],
                          camera_transform_source=geometry['source'],target_selection=selection)
            return result
        except (KeyError,TypeError,ValueError,cv2.error) as error:
            return {**blocked,'reason':str(error)}

    def prepare_multicamera(self, snapshots, selections, *, preferred=None,
                            comparison_tolerance_m=None):
        """Per-camera boxes/geometry remain separate; never average a disagreement.

        The caller supplies current snapshots and each camera's own selection.
        Missing/occluded views are not manufactured from another camera's box.
        """
        from copy import deepcopy
        from planning.object_grasp import camera_evidence
        previews = {}
        stamps = []
        for camera,snapshot in snapshots.items():
            if snapshot.camera_id != camera:
                raise ValueError('multicamera_source_mismatch')
            if camera not in selections:
                previews[camera] = {'status':'observe','revision':snapshot.revision,
                    'execution_authorized':False,'reason':'target_not_selected_in_this_camera'}
            else:
                previews[camera] = self.prepare(snapshot,selections[camera])
            stamps.append(snapshot.robot_state['camera'][camera]['received_unix_ns'])
        evidence = camera_evidence(previews,preferred=preferred,
                                   comparison_tolerance_m=comparison_tolerance_m)
        selected = evidence['selected_camera']
        result = {'status':'preview' if selected else 'observe',
                  'execution_authorized':False,'camera_previews':previews,
                  'camera_evidence':evidence,
                  'observation_skew_ms':(max(stamps)-min(stamps))/1e6 if stamps else None}
        if selected:
            result['selected_preview'] = deepcopy(previews[selected])
            if evidence['cross_camera_status']=='inconsistent':
                result['selected_preview']['blockers'].append('cross_camera_position_inconsistent')
        return result
