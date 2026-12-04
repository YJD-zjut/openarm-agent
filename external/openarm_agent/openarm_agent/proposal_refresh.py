"""Refresh a visual proposal, not its old execution permission.

The initial observation must have been fresh when inference started. Current
5s image/joint freshness is still required after refresh. Matching is explicitly
limited to a unique red target profile; it is not general instance recognition.
No request submission, motion or controller API exists in this module.
"""
from datetime import datetime, timezone
import cv2
import numpy as np

from .grasp_preparation import target_selection
from .schemas import Skill


def _image(snapshot):
    image = cv2.imdecode(np.frombuffer(snapshot.images[snapshot.camera_id],np.uint8),cv2.IMREAD_COLOR)
    if image is None:raise ValueError('refresh_image_decode_failed')
    return image


def _red_boxes(image):
    hsv = cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    mask = (((hsv[:,:,0]<=12)|(hsv[:,:,0]>=170))&(hsv[:,:,1]>=90)).astype(np.uint8)
    mask = cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
    count,labels,stats,_ = cv2.connectedComponentsWithStats(mask,8)
    boxes = []
    for s in stats[1:]:
        if s[cv2.CC_STAT_AREA] >= 100:
            x,y,w,h,area = map(int,s)
            boxes.append([x,y,x+w-1,y+h-1])
    return [np.asarray(box,float) for box in boxes]


def _iou(a,b):
    size = np.maximum(0,np.minimum(a[2:],b[2:])-np.maximum(a[:2],b[:2]))
    intersection = float(np.prod(size))
    union = float(np.prod(a[2:]-a[:2])+np.prod(b[2:]-b[:2])-intersection)
    return intersection/max(1e-9,union)


def _matched_box(image, reference, minimum_iou):
    boxes = _red_boxes(image)
    if not boxes:raise ValueError('refresh_target_missing_or_ambiguous')
    matches = [box for box in boxes if _iou(box,reference)>=minimum_iou]
    if not matches:raise ValueError('refresh_target_association_failed')
    if len(matches)!=1:raise ValueError('refresh_target_missing_or_ambiguous')
    return matches[0]


class ProposalRefresher:
    """Bound proposals to a new observation and repeat geometry on new RGB-D.

    Pose comparisons reuse the current executor's 0.003rad start comparison and
    3mm/1deg task arrival defaults. These do not modify any live controller gate.
    IoU thresholds concern identity consistency, not physical placement accuracy.
    """
    def __init__(self, config, *, max_proposal_age_s=30., max_joint_change_rad=.003,
                 max_tcp_change_m=.003, max_tcp_change_deg=1., minimum_iou=.5):
        self.config = config
        self.max_proposal_age_s = max_proposal_age_s
        self.max_joint_change_rad = max_joint_change_rad
        self.max_tcp_change_m = max_tcp_change_m
        self.max_tcp_change_deg = max_tcp_change_deg
        self.minimum_iou = minimum_iou
        limits=[max_proposal_age_s,max_joint_change_rad,max_tcp_change_m,max_tcp_change_deg]
        if not np.isfinite(limits).all() or min(limits)<=0 or not 0<minimum_iou<=1:
            raise ValueError('invalid_proposal_refresh_policy')

    def validate(self, original, refreshed, answer, *, now=None):
        from .visual_task import require_fresh
        now = now or datetime.now(timezone.utc)
        require_fresh(refreshed,now)
        if original.camera_id != refreshed.camera_id:
            raise ValueError('refresh_camera_changed')
        camera = original.camera_id
        old = original.robot_state['camera'][camera]
        new = refreshed.robot_state['camera'][camera]
        age = (now.timestamp()*1e9-old['received_unix_ns'])/1e9
        if not 0<=age<=self.max_proposal_age_s:raise ValueError('proposal_too_old')
        if original.revision==refreshed.revision or new['received_unix_ns']<=old['received_unix_ns']:
            raise ValueError('refresh_revision_or_image_not_advanced')
        if (not isinstance(old.get('camera_serial'),str) or not old['camera_serial']
                or new.get('camera_serial')!=old['camera_serial']):
            raise ValueError('refresh_camera_identity_unconfirmed')
        oq,nq = original.robot_state['joint_state'],refreshed.robot_state['joint_state']
        if oq.get('name')!=nq.get('name'):
            raise ValueError('refresh_joint_order_changed')
        q0,q1 = np.asarray(oq['position'],float),np.asarray(nq['position'],float)
        if q0.shape!=(7,) or q1.shape!=(7,) or not np.isfinite([q0,q1]).all():
            raise ValueError('refresh_joint_state_invalid')
        if np.max(abs(q1-q0))>self.max_joint_change_rad:
            raise ValueError('refresh_robot_pose_changed')
        from planning.object_grasp import transform
        t0,t1 = transform(original.tcp_fk['T_base_tcp']),transform(refreshed.tcp_fk['T_base_tcp'])
        if not original.tcp_fk.get('frame_id') or original.tcp_fk['frame_id']!=refreshed.tcp_fk.get('frame_id'):
            raise ValueError('refresh_fk_frame_changed')
        translation=float(np.linalg.norm(t1[:3,3]-t0[:3,3]))
        angle=float(np.degrees(np.arccos(np.clip((np.trace(t0[:3,:3].T@t1[:3,:3])-1)/2,-1,1))))
        if translation>self.max_tcp_change_m or angle>self.max_tcp_change_deg:
            raise ValueError('refresh_tcp_pose_changed')
        if self.config.get('perception_profile')!='red_cube_50mm' or answer.get('target_id') not in self.config.get('profile_target_ids',[]):
            raise ValueError('refresh_target_validator_not_implemented')
        skill=Skill(answer['skill'])
        if skill not in (Skill.PREPARE_GRASP,Skill.MOVE_TO_OBSERVATION_POSE):
            raise ValueError('refresh_skill_not_implemented')
        selection=target_selection(answer)
        old_image,new_image = _image(original),_image(refreshed)
        if old_image.shape!=new_image.shape:raise ValueError('refresh_image_size_changed')
        h,w=old_image.shape[:2]
        model_box=np.asarray(selection['bbox_1000'])*[w-1,h-1,w-1,h-1]/1000
        # The VLM's selected object, not all red objects in the entire scene,
        # defines the association region. Unrelated red labels stay unrelated.
        old_box = _matched_box(old_image,model_box,self.minimum_iou)
        new_box = _matched_box(new_image,old_box,self.minimum_iou)
        old_match,new_match=_iou(old_box,model_box),_iou(old_box,new_box)
        if min(old_match,new_match)<self.minimum_iou:
            raise ValueError('refresh_target_association_failed')
        revised=dict(answer)
        revised['bbox_1000']=(new_box/[w-1,h-1,w-1,h-1]*1000).tolist()
        return revised,{'decision_revision':original.revision,'refreshed_revision':refreshed.revision,
            'target_match_method':'unique_roi_red_component_and_mutual_overlap_not_general_instance_identity',
            'original_model_box_iou':old_match,'between_frames_box_iou':new_match,
            'joint_change_rad':float(np.max(abs(q1-q0))),'tcp_translation_m':translation,
            'tcp_rotation_deg':angle,'original_image_age_s':age,
            'fresh_image_age_s':(now.timestamp()*1e9-new['received_unix_ns'])/1e9,
            'execution_authorized':False,'path_and_geometry_must_be_rechecked':True}
