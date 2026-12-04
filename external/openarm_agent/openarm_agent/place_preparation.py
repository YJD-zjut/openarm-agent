"""Agent selects a visible support-region polygon; program computes TCP poses.

Preview adapter only. All geometry/strategy parameters are explicit inputs,
not new live execution defaults. Uses existing snapshot RGB-D transport.
"""
import numpy as np
from planning.prepare_place import prepare_place_from_rgbd


class PlacePreparer:
    def __init__(self, camera_geometry):
        self.camera_geometry = camera_geometry

    def prepare(self, snapshot, selection, *, tcp_object, object_dimensions,
                heading_base, support_normal_hint, clearance_m, preplace_offset_m):
        blocked = {'status': 'observe', 'revision': snapshot.revision, 'execution_authorized': False}
        try:
            if selection['revision'] != snapshot.revision:
                raise ValueError('place_selection_revision_mismatch')
            camera = snapshot.camera_id; meta = snapshot.robot_state['rgbd'][camera]
            if meta['snapshot_revision'] != snapshot.revision:
                raise ValueError('place_depth_revision_mismatch')
            intr = meta['intrinsics']
            polygon = np.asarray(selection['polygon_1000'], float)
            if polygon.ndim != 2 or polygon.shape[1] != 2 or len(polygon) < 3 or np.any(polygon<0) or np.any(polygon>1000):
                raise ValueError('invalid_place_region')
            polygon = polygon * [(intr['width']-1)/1000, (intr['height']-1)/1000]
            depth = np.frombuffer(snapshot.depth_images[camera], dtype='<f4').reshape(intr['height'],intr['width'])
            geometry = self.camera_geometry(snapshot)
            if not geometry.get('source'):
                raise ValueError('place_camera_transform_source_missing')
            result = prepare_place_from_rgbd(depth,meta,polygon,
                camera_to_base=geometry['T_base_camera'],revision=snapshot.revision,
                paired_revision=meta['snapshot_revision'],tcp_object=tcp_object,
                object_dimensions=object_dimensions,heading_base=heading_base,
                support_normal_hint=support_normal_hint,clearance_m=clearance_m,
                preplace_offset_m=preplace_offset_m)
            result.update(destination_id=selection['destination_id'],camera_id=camera,
                camera_transform_source=geometry['source'],geometry_verified=geometry.get('verified') is True)
            return result
        except (ValueError,TypeError,KeyError) as exc:
            return {**blocked,'reason':str(exc)}
