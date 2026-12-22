"""Read-only native RGB-D adapter to existing Scene Engine visible geometry.

No model invocation, camera capture, privileged object state or collision update.
Native vision.project uses the renderer's half-pixel convention; do not silently
substitute the separate real-camera aligned-depth convention in View.__init__.
"""
import hashlib
import json
from pathlib import Path
import numpy as np
from openarm_mcp.scene_geometry import View
from planning.object_grasp import transform
from vision import project


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def archived_view(root, snapshot_id, camera, expected_image_sha256):
    root=Path(root)
    path=root/(snapshot_id+'.json')
    snapshot=json.loads(path.read_text())
    if snapshot['run_id']!=root.name or snapshot['snapshot_id']!=snapshot_id:
        raise ValueError('archived snapshot identity mismatch')
    frame=snapshot['frames'][camera]
    parts=frame['components']
    if (frame['camera_name']!=camera or frame['sim_time']!=snapshot['sim_time']
            or frame['revision']!=snapshot_id+camera or parts['aligned'] is not True):
        raise ValueError('unpaired native RGB-D')
    image=root/parts['image']
    depth_path=root/parts['depth_m']
    if digest(image)!=expected_image_sha256:
        raise ValueError('segmentation image identity mismatch')
    depth=np.load(depth_path,allow_pickle=False)
    k=parts['intrinsics']
    if (depth.shape!=(k['height'],k['width']) or
            not np.isfinite([k['fx'],k['fy'],k['ppx'],k['ppy']]).all() or min(k['fx'],k['fy'])<=0):
        raise ValueError('invalid native depth or intrinsics')
    matrix=transform(frame['T_base_optical'])
    # Reuse existing inliers/geometry unchanged; only native observation decoding
    # differs from the hardware View constructor. No working calibration edited.
    view=View.__new__(View)
    view.depth=depth
    view.raw_depth=depth
    view.valid=np.isfinite(depth)&(depth>0)
    view.xyz=project(depth,matrix,k)
    view.source=dict(run_id=root.name,snapshot_id=snapshot_id,camera=camera,
        revision=frame['revision'],sim_s=snapshot['sim_time'],frame='base',units='m',
        rgb_sha256=expected_image_sha256,depth_file_sha256=digest(depth_path),
        capture_record_sha256=digest(path),intrinsics=k,T_base_optical=matrix.tolist(),
        calibration_source='Original archived native renderer capture, not a real-camera calibration claim.',
        historical=True,fused=False,physical_identity=None,execution_authority=False)
    return view


def measure(root, prediction_path, masks_path):
    prediction=json.loads(Path(prediction_path).read_text())
    source=prediction['source']
    if prediction['image_sha256']!=source.get('image_sha256',prediction['image_sha256']):
        raise ValueError('prediction source image mismatch')
    view=archived_view(root,source['snapshot_id'],source['camera'],prediction['image_sha256'])
    if source['run_id']!=view.source['run_id'] or source['sim_s']!=view.source['sim_s']:
        raise ValueError('prediction run/time mismatch')
    masks=np.load(masks_path,allow_pickle=False)['masks']
    if (masks.dtype!=bool or masks.shape!=(prediction['instances'],*view.valid.shape)
            or hashlib.sha256(masks.tobytes()).hexdigest()!=prediction['mask_array_sha256']):
        raise ValueError('prediction mask identity mismatch')
    rows=[]
    for index,mask in enumerate(masks):
        row=dict(instance=index,score=prediction['scores'][index],mask_pixels=int(mask.sum()),
                 valid_depth_pixels=int((mask&view.valid).sum()))
        try:
            row['geometry']=view.geometry(mask)
        except ValueError as exc:
            row['geometry_error']=str(exc)
        rows.append(row)
    return dict(source=view.source,query=prediction['query'],instances=rows,
        segmentation_request_id=prediction['request_id'],prediction_sha256=digest(prediction_path),
        physical_identity=None,physical_carrying=None,grasp_authorized=False,
        limitations='Visible model-selected geometry only. Mask errors, occlusion and sampled depth bias remain. No object completion, cross-view association, live freshness or task success established.')
