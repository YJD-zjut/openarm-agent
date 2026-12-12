"""Dual RGB-D decision evidence, not a new detector, planner or Agent loop.

Reuses baseline review_multimodal_grasp_readiness/review_saved_grasp_attempt
math for depth availability, corrected optical rays and nominal jaw envelopes.
No fresh full-box fit is required to PRESENT prior evidence; applicability is
unknown until the Agent compares views. This module never authorizes execution.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import struct

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

ROOT=Path(__file__).resolve().parents[4]
ADAPTER=ROOT/'integrations/codex_openarm_mcp'
BUNDLES=ADAPTER/'runtime/skills'
LIMIT=2*1024*1024


def read_json(path):
    if path.is_symlink() or path.stat().st_size>LIMIT:raise ValueError('evidence_file_invalid')
    return json.loads(path.read_text())


def finite_stats(values):
    return np.percentile(values,[5,50,95],axis=0).tolist() if len(values) else None


def origin_transform(origin):
    t=np.eye(4)
    if origin is not None:
        t[:3,:3]=Rotation.from_euler('xyz',origin.rpy or [0,0,0]).as_matrix()
        t[:3,3]=origin.xyz or [0,0,0]
    return t


class DecisionEvidence:
    def __init__(self,geometry):
        self.geometry=geometry;self.model=geometry.model
        sealed=ROOT/'baselines/20261130_agent_grasp_lift_v1/snapshot'
        self.mesh_path=sealed/'host_dependencies/home/yjd/openarm_ws/src/openarm_description/meshes/ee/openarm_hand/collision/finger.stl'
        raw=self.mesh_path.read_bytes();count=struct.unpack_from('<I',raw,80)[0]
        if len(raw)!=84+50*count:raise ValueError('sealed_finger_mesh_invalid')
        self.mesh=np.unique(np.concatenate([np.frombuffer(raw,dtype='<f4',count=9,
                    offset=84+i*50+12).reshape(3,3) for i in range(count)]),axis=0)
        self.mesh_hash=hashlib.sha256(raw).hexdigest()

    @staticmethod
    def driver_is_current(driver):
        """Provenance only: an old retained-state JSON is not a running driver."""
        if type(driver) is not int or driver<=0:return False
        try:
            manifest=read_json(ROOT/'generated/stage3_gripper_measured_start_v2_20261130/staging/manifest.json')
            maps=Path('/proc')/str(driver)/'maps'
            return manifest['library'] in maps.read_text()
        except (OSError,ValueError,KeyError):return False

    def camera_analysis(self,frame):
        parts=frame.get('components',{});meta=parts.get('rgbd_metadata')
        row={'source':frame.get('source'),'revision':frame.get('revision'),
             'camera_name':frame.get('camera_name'),'pairing':frame.get('pairing'),
             'timestamps':deepcopy(parts.get('image',{})),
             'robot_evidence':deepcopy(frame.get('robot_evidence')),
             'valid':False,'verified':False,'raw_depth_semantics':'Original aligned depth, not fully corrected color-camera Z',
             'calibration_reference':deepcopy(frame.get('calibration_reference'))}
        if not meta or not frame.get('depth_bytes') or not frame.get('image_bytes'):
            row['missing_reason']='rgbd_or_color_missing';return row,None
        intr=meta['intrinsics'];depth=np.frombuffer(frame['depth_bytes'],dtype='<f4').reshape(intr['height'],intr['width'])
        image=cv2.imdecode(np.frombuffer(frame['image_bytes'],np.uint8),cv2.IMREAD_COLOR)
        if image is None or image.shape[:2]!=depth.shape:
            row['missing_reason']='color_depth_size_mismatch';return row,None
        valid=np.isfinite(depth)&(depth>0)
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
        # Baseline red segmentation rule, diagnostic pixels only, NOT identity association.
        red=(((hsv[:,:,0]<12)|(hsv[:,:,0]>170))&(hsv[:,:,1]>90)&(hsv[:,:,2]>45)).astype(np.uint8)
        count,labels,stats,_=cv2.connectedComponentsWithStats(red)
        mask=np.zeros(depth.shape,bool)
        if count>1:
            mask=cv2.erode((labels==1+np.argmax(stats[1:,cv2.CC_STAT_AREA])).astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)
        usable=mask&valid;box=cv2.boundingRect(mask.astype(np.uint8))
        row.update(valid=True,intrinsics=deepcopy(intr),rgbd_metadata=deepcopy(meta),
            full_frame_depth={'pixels':int(depth.size),'valid_pixels':int(valid.sum()),
                'valid_fraction':float(valid.mean()),'raw_depth_percentiles_m':finite_stats(depth[valid])},
            visible_red_surface={'segmentation':'baseline HSV largest red component, eroded3x3; not a verified object ID',
                'pixels':int(mask.sum()),'valid_depth_pixels':int(usable.sum()),
                'valid_fraction':float(usable.sum()/max(1,mask.sum())),
                'bbox_xywh_px':list(box),'raw_depth_percentiles_m':finite_stats(depth[usable]),
                'touches_image_border':bool(mask[0].any() or mask[-1].any() or mask[:,0].any() or mask[:,-1].any()),
                'complete_target_geometry_established':False},
            depth_interpretation='Depth availability statistics do not measure contact, pad clearance or whole-object pose.')
        correction=meta.get('depth_from_color')
        if correction and not np.any(intr['coeffs']):
            y,x=np.nonzero(usable);rays=np.c_[(x-intr['ppx'])/intr['fx'],(y-intr['ppy'])/intr['fy'],np.ones(len(x))]
            scale=rays@np.asarray(correction['z_row']);keep=scale>.01
            rays=rays[keep];raw=depth[y[keep],x[keep]]
            optical=rays*((raw-correction['z_translation_m'])/scale[keep])[:,None]
            optical=optical[np.isfinite(optical).all(axis=1)&(optical[:,2]>0)]
            row['visible_red_surface'].update(corrected_optical_points=len(optical),
                corrected_optical_xyz_percentiles_m=finite_stats(optical))
            camera=frame.get('camera_name');state=parts.get('joint_state')
            reference=frame.get('calibration_reference') or {}
            if state and reference.get('camera_serial_matches'):
                by_name=dict(zip(state['name'],state['position']));q=[by_name[n] for n in self.model.joint_names]
                tcp=self.model.forward(q);transform=self.geometry.base_camera if camera=='d415' else tcp@self.geometry.hand
                base=optical@transform[:3,:3].T+transform[:3,3]
                local=(base-tcp[:3,3])@tcp[:3,:3]
                index=np.linspace(0,len(optical)-1,min(24,len(optical)),dtype=int) if len(optical) else []
                row['visible_red_surface'].update(base_xyz_bounds_m=[base.min(axis=0).tolist(),base.max(axis=0).tolist()] if len(base) else None,
                    base_xyz_samples_m=base[index].tolist(),
                    tcp_xyz_samples_m=local[index].tolist(),
                    base_xyz_percentiles_m=finite_stats(base),tcp_xyz_percentiles_m=finite_stats(local),
                    transform_scope='historical unverified camera chain + this camera paired encoder FK; NOT independently measured object pose',
                    rigid_correspondences_established=False)
        else:row['deprojection_missing_reason']='depth_from_color_missing_or_distortion_unsupported'
        row['visible_red_surface']['outliers_not_removed']=True
        row['visible_red_surface']['is_full_object_pose_estimate']=False
        # Per-camera scale is explicit, raw depth is retained unchanged as resource.
        display=np.zeros(depth.shape,np.uint8);scale=None
        if valid.any():
            lo,hi=np.percentile(depth[valid],[2,98]);hi=max(float(hi),float(lo)+1e-6)
            display[valid]=np.clip((depth[valid]-lo)/(hi-lo)*255,0,255).astype(np.uint8)
            scale=[float(lo),hi]
        colored=cv2.applyColorMap(display,cv2.COLORMAP_VIRIDIS);colored[~valid]=[128,128,128]
        ok,png=cv2.imencode('.png',colored)
        row['depth_visualization']={'encoding':'png','scale_raw_depth_m':scale,'invalid_color':'grey',
            'scale_scope':'per camera/frame; do not compare colors across cameras as world motion'}
        return row,png.tobytes() if ok else None

    def finger_vertices(self, tcp, slide):
        # Existing model TCP is fixed hand+Z67mm; derive its actual URDF joint.
        hand_tcp=next(j for j in self.model.robot.joints if j.child==self.model.tip_link)
        if hand_tcp.parent!='openarm_right_hand' or hand_tcp.joint_type!='fixed':
            raise ValueError('unexpected_tcp_model_chain')
        hand=tcp@np.linalg.inv(origin_transform(hand_tcp.origin))
        for side in ('right','left'):
            link='openarm_right_'+side+'_finger';joint=next(j for j in self.model.robot.joints if j.child==link)
            collision=self.model.robot.link_map[link].collision
            t=hand@origin_transform(joint.origin);t[:3,3]+=t[:3,:3]@np.asarray(joint.axis)*slide
            t=t@origin_transform(collision.origin)
            vertices=(self.mesh*np.asarray(collision.geometry.scale or [1,1,1]))@t[:3,:3].T+t[:3,3]
            yield side, vertices

    def fingers(self,frame):
        evidence=frame.get('robot_evidence') or {};tcp_info=evidence.get('tcp_pose');gripper=evidence.get('gripper')
        if not tcp_info or not gripper:return {'available':False,'reason':'paired_gripper_or_fk_missing'}
        tcp=np.asarray(tcp_info['T_base_tcp']);slide=gripper['positions'][0]
        rows=[]
        try:
            meshes = list(self.finger_vertices(tcp, slide))
        except ValueError:
            return {'available':False,'reason':'unexpected_tcp_model_chain'}
        for side, vertices in meshes:
            local=(vertices-tcp[:3,3])@tcp[:3,:3]
            rows.append({'side':side,'tcp_bounds_m':[local.min(0).tolist(),local.max(0).tolist()],
                         'observed_in_image':None,'source':'sealed nominal collision mesh + paired measured mirrored finger1 slide'})
        return {'available':True,'finger_slide_m':slide,'joint_stamp_ns':gripper['ros_stamp_ns'],
                'revision':frame['revision'],'nominal_envelopes':rows,'mesh_sha256':self.mesh_hash,
                'verified':False,'interpretation':'Predicted geometry, not observed finger contact, jaw gap or force.'}

    @staticmethod
    def camera_decision_summary(camera,row):
        """Expose the key per-camera RGB-D facts without requiring deep JSON traversal."""
        summary={'camera_name':camera,'valid':row.get('valid',False),
                 'revision':row.get('revision'),'missing_reason':row.get('missing_reason')}
        if not row.get('valid'):
            return summary
        summary['jaw_geometry']=deepcopy(row.get('nominal_finger_geometry',{'available':False,'reason':'paired_gripper_or_fk_missing'}))
        surface=row.get('visible_red_surface',{})
        full=row.get('full_frame_depth',{})
        summary.update(
            full_frame_valid_depth_fraction=full.get('valid_fraction'),
            red_surface={
                'segmentation':surface.get('segmentation'),
                'pixels':surface.get('pixels'),
                'valid_depth_pixels':surface.get('valid_depth_pixels'),
                'valid_depth_fraction':surface.get('valid_fraction'),
                'bbox_xywh_px':surface.get('bbox_xywh_px'),
                'touches_image_border':surface.get('touches_image_border'),
                'raw_depth_percentiles_m':surface.get('raw_depth_percentiles_m'),
                'corrected_optical_xyz_percentiles_m':surface.get('corrected_optical_xyz_percentiles_m'),
                'base_xyz_percentiles_m':surface.get('base_xyz_percentiles_m'),
                'tcp_xyz_percentiles_m':surface.get('tcp_xyz_percentiles_m'),
                'complete_target_geometry_established':surface.get('complete_target_geometry_established'),
                'rigid_correspondences_established':surface.get('rigid_correspondences_established'),
                'transform_scope':surface.get('transform_scope'),
                'outliers_not_removed':surface.get('outliers_not_removed'),
            })
        return summary

    def reference(self,frames,bundle_id):
        if bundle_id is None:
            try:
                state=read_json(ROOT/'generated/j4_terminal_test/last_cartesian_state.json')
                source=Path(state['source']).resolve();relative=source.relative_to(BUNDLES.resolve())
                bundle_id=relative.parts[0]
            except (OSError,ValueError,KeyError,TypeError):return None,[]
        if type(bundle_id) is not str or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',bundle_id):
            raise ValueError('invalid_reference_bundle_id')
        directory=(BUNDLES/bundle_id).resolve()
        if not directory.is_relative_to(BUNDLES.resolve()):raise ValueError('reference_directory_denied')
        manifest=read_json(directory/'bundle.json')
        artifact=directory/'decision_evidence_reference.json'
        if hashlib.sha256(artifact.read_bytes()).hexdigest()!=manifest.get('sha256',{}).get('decision_evidence_reference'):
            raise ValueError('reference_hash_mismatch')
        reference=read_json(artifact)
        if reference.get('source')!='recorded_current_task_observation' or reference.get('replay') is not False:
            raise ValueError('live_reference_source_mismatch')
        if any(f.get('source')!='robot_bridge' for f in frames.values()):raise ValueError('live_reference_not_for_replay')
        driver=read_json(ROOT/'generated/j4_terminal_test/last_cartesian_state.json')['driver_pid']
        if driver!=manifest['driver_pid'] or driver!=reference['driver_pid']:raise ValueError('reference_driver_mismatch')
        if not self.driver_is_current(driver):raise ValueError('reference_driver_no_longer_running')
        result=read_json(directory/'execution/result.json')
        if result.get('success') is not True:
            from .stage_evidence import StageEvidence
            stage=StageEvidence().current()
            if (result.get('status')!='succeeded' or stage.get('receipt',{}).get('bundle_id')!=bundle_id
                or hashlib.sha256((directory/'execution/result.json').read_bytes()).hexdigest()!=stage['receipt'].get('result_sha256')):
                raise ValueError('prior_execution_not_completed')
        stamps=[f.get('components',{}).get('image',{}).get('received_unix_ns') for f in frames.values()]
        if any(type(t) is not int or t<=reference['capture_received_unix_ns'] for t in stamps):
            raise ValueError('reference_is_not_earlier_than_current_frames')
        images=[]
        for row in reference.pop('image_files',[]):
            path=Path(row['path']).resolve()
            if (not any(path.is_relative_to(p.resolve()) for p in (ADAPTER/'acceptance',ADAPTER/'runtime/evidence')) or path.is_symlink() or path.stat().st_size>LIMIT):
                raise ValueError('reference_image_path_denied')
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=row['sha256']:raise ValueError('reference_image_hash_mismatch')
            if cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR) is None:raise ValueError('reference_image_invalid')
            images.append({'label':'earlier_'+row['camera_name']+'_rgb','mime_type':'image/jpeg','bytes':raw})
        reference.update(bundle_id=bundle_id,execution_feedback=result,
            applicability='unknown: Agent must compare earlier/current views; neither disappearance nor stationarity is asserted',
            is_current_measurement=False)
        # Baseline conditional earlier geometry -> current TCP relation, per camera FK.
        surface=reference.get('geometry',{}).get('surface')
        if surface:
            normal=np.asarray(surface['normal_base']);center=np.asarray(surface['top_center_base_m'])-.025*normal
            foot=np.asarray(surface['footprint_base_m']);corners=np.r_[foot,foot-.05*normal]
            reference['conditional_current_tcp_relations']={}
            for camera,frame in frames.items():
                tcp=(frame.get('robot_evidence') or {}).get('tcp_pose')
                if not tcp:continue
                t=np.asarray(tcp['T_base_tcp']);local=(corners-t[:3,3])@t[:3,:3];c=(center-t[:3,3])@t[:3,:3]
                reference['conditional_current_tcp_relations'][camera]={'paired_revision':frame['revision'],
                    'target_center_tcp_m_if_object_unchanged':c.tolist(),
                    'target_bounds_tcp_m_if_object_unchanged':[local.min(0).tolist(),local.max(0).tolist()],
                    'contact_center_error_tcp_mm_if_object_unchanged':((c-np.array([0,0,.0134202646484]))*1000).tolist(),
                    'condition':'ONLY IF same target remained stationary; uses earlier geometry and unverified transforms'}
        return reference,images

    def build(self,frames,reference_bundle_id=None):
        report={'camera_roles':{'d415':'fixed global target/table and before/after context',
            'd435':'wrist local target/pad relationship and depth availability'},
            'decision_summary':{},'camera_evidence':{},'cross_camera_synchronized':False,'point_cloud_fusion_performed':False,
            'execution_authorized':False,'stationarity_verified':False,'stationarity_status':'not_assessed_by_this_summary','reference':None,
            'interpretation_scope':'Observation evidence, not a grasp workflow or generic-motion admission check.',
            'interpretation_rules':[
              'Use both RGB views, visible target coverage, valid depth counts AND fractions, depth distribution and geometry-fit evidence. Depth missingness alone does not establish occlusion or an obstacle.',
              'verified=false/unknown here means unassessed evidence, not a global prohibition on robot actions. Actual unknown execution, collision failures and physical guards remain binding.',
              'Depth quantiles are not tracked material-point motion or observed contact. Encoder FK is not external object motion.'],
            'grasp_specific_guidance':[
              'For an ongoing grasp, review current target applicability from paired before/after views; a missing fresh full-box fit is not proof the target moved.',
              'prepare_skill_execution with target_still_applicable=null can review grasp evidence without motion; it is not required for generic actions.',
              'The hidden open right finger is model-predicted from measured slide and paired FK, never observed contact. Invisibility alone is not a closure blocker. Preserve the original two-jaw and closing checks.']}

        images=[]
        for camera in ('d415','d435'):
            if camera not in frames:
                report['camera_evidence'][camera]={'valid':False,'missing_reason':'camera_not_captured'};continue
            try:
                row,png=self.camera_analysis(frames[camera]);row['nominal_finger_geometry']=self.fingers(frames[camera])
                report['camera_evidence'][camera]=row
                if png:images.append({'label':'current_'+camera+'_raw_depth_visualization','mime_type':'image/png','bytes':png})
            except (ValueError,KeyError,TypeError,IndexError,cv2.error):
                report['camera_evidence'][camera]={'valid':False,'revision':frames[camera].get('revision'),'missing_reason':'rgbd_analysis_failed'}
        report['decision_summary']={camera:self.camera_decision_summary(camera,row)
                                    for camera,row in report['camera_evidence'].items()}
        try:
            report['reference'],earlier=self.reference(frames,reference_bundle_id);images.extend(earlier)
            if report['reference']:
                relations=report['reference'].get('conditional_current_tcp_relations',{})
                for camera,relation in relations.items():
                    fingers=report['camera_evidence'].get(camera,{}).get('nominal_finger_geometry',{})
                    if not fingers.get('available'):continue
                    pads=sorted(fingers['nominal_envelopes'],key=lambda p:np.mean(np.array(p['tcp_bounds_m'])[:,1]))
                    low=pads[0]['tcp_bounds_m'][1][1];high=pads[1]['tcp_bounds_m'][0][1]
                    target=np.array(relation['target_bounds_tcp_m_if_object_unchanged'])
                    relation['conditional_nominal_jaw_comparison']={
                        'closing_axis':'TCP Y','nominal_inner_envelope_y_m':[low,high],
                        'negative_side_clearance_mm':float((target[0,1]-low)*1000),
                        'positive_side_clearance_mm':float((high-target[1,1])*1000),
                        'pad_xz_interval_overlaps_m':[
                            {'side':pad['side'],'x_overlap':float(min(pad['tcp_bounds_m'][1][0],target[1,0])-max(pad['tcp_bounds_m'][0][0],target[0,0])),
                             'z_overlap':float(min(pad['tcp_bounds_m'][1][2],target[1,2])-max(pad['tcp_bounds_m'][0][2],target[0,2]))}
                            for pad in pads],
                        'meaning':'Conditional nominal intervals only; NOT contact, physical opening measurement, closing-sweep certificate or execution admission.'}
        except (OSError,ValueError,KeyError,TypeError):report['reference_error']='matching_prior_task_evidence_unavailable_or_invalid'
        report['closure_geometry_review']=closure_geometry_review(report)
        return report,images


def closure_geometry_review(report):
    """Expose evidence, never infer physical readiness or change admission."""
    rows={}
    relations=(report.get('reference') or {}).get('conditional_current_tcp_relations',{})
    for camera,row in report.get('camera_evidence',{}).items():
        jaw=row.get('nominal_finger_geometry',{})
        relation=relations.get(camera,{})
        comparison=relation.get('conditional_nominal_jaw_comparison')
        rows[camera]={'revision':row.get('revision'),
            'measured_slide_m':jaw.get('finger_slide_m'),
            'joint_stamp_ns':jaw.get('joint_stamp_ns'),
            'two_finger_model_available':jaw.get('available') is True and len(jaw.get('nominal_envelopes',[]))==2,
            'finger_envelopes':deepcopy(jaw.get('nominal_envelopes',[])),
            'target_comparison_if_unchanged':deepcopy(comparison),
            'target_relation_condition':relation.get('condition'),
            'missing_evidence':(['paired_gripper_and_FK_geometry'] if not jaw.get('available') else [])
                + (['applicable_target_to_jaw_geometry'] if comparison is None else [])}
    return {'right_open_finger_visibility_required':False,
        'hidden_right_finger_evidence_type':'model_prediction_from_measured_slide_and_paired_encoder_FK',
        'camera_evidence':rows,'grasp_ready':None,'two_jaw_geometry_verified':None,
        'execution_authorized':False,
        'decision_rule':'Do not reject or retreat solely because the open right finger is invisible. Review predicted BOTH jaws against dual RGB-D target evidence and applicable prior geometry. A visible conflict, missing measured opening/FK, invalid target applicability or failed original checks remains blocking. The Agent must cite actual evidence; no automatic true.',
        'limitations':'Nominal collision meshes are not independently measured pad/contact/force geometry. Conditional target relations require confirming that the target remained applicable.'}
