"""Thin pure-geometry reuse. No SessionPlanner, execution, scene or ROS imports."""
from copy import deepcopy
import hashlib
import http.client
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

from .contracts import isolated_plan_scope
from .errors import AdapterError

TOOLS = ('prepare_grasp_preview','check_grasp_plan')
ROOT = Path(__file__).resolve().parents[4]
SEALED = ROOT/'baselines/20261130_agent_grasp_lift_v1/snapshot/project'
SESSION = SEALED/'results/agent_restart_20261130_1796009473715929446'


def validate_geometry_source(path,current,sealed,approvals):
    """Keep source pinning; permit only the explicit approved face-alignment edit."""
    if current==sealed:return
    record=approvals.get('files',{}).get(path,{})
    if (path!='planning/grasp_frames.py' or record.get('policy')!='opposing_box_faces_v2'
        or record.get('sealed_sha256')!=hashlib.sha256(sealed).hexdigest()
        or record.get('approved_sha256')!=hashlib.sha256(current).hexdigest()):
        raise AdapterError('baseline_source_mismatch','Geometry source is neither sealed nor the specifically approved face-alignment version.')


def preload_geometry():
    import cv2
    import numpy as np
    import yaml
    sys.path.insert(0,str(ROOT/'src'))
    from planning.object_grasp import preview_object_grasp
    from planning.grasp_frames import grasp_candidates
    from controllers.serial_chain_kinematics import SerialChainKinematics
    approval_path=ROOT/'integrations/codex_openarm_mcp/approved_geometry_sources.json'
    approvals=json.loads(approval_path.read_text()) if approval_path.exists() else {}
    for path in ('planning/object_grasp.py','planning/grasp_frames.py','controllers/serial_chain_kinematics.py'):
        validate_geometry_source(path,(ROOT/'src'/path).read_bytes(),(SEALED/'src'/path).read_bytes(),approvals)
    model,hand,base_camera = camera_transforms(SerialChainKinematics,np,yaml)
    return cv2,np,preview_object_grasp,model,hand,base_camera


def support_summary(candidates, support, requested):
    """Summarize optional evidence without selecting or authorizing a pose."""
    counts = {kind: sum(c.get('pose_estimate_kind') == kind for c in candidates)
              for kind in ('raw', 'support_constrained')}
    summary = dict(candidate_counts=counts, execution_authorized=False)
    if not requested:
        summary.update(status='not_requested', hint=(
            'If visibly resting flat, an optional separate tabletop support_region_1000 '
            'and support_reason in this camera can add a comparison. Omit if uncertain.'))
    elif not support.get('accepted'):
        summary.update(status='unavailable', reasons=support.get('rejection_reasons')
                       or ['target_surface_unavailable'])
    else:
        metrics = support.get('metrics', {})
        summary.update(status='hypothesis', differences={
            k: metrics[k] for k in ('translation_norm_mm', 'rotation_delta_deg',
                                    'original_top_plane_rms_mm', 'support_top_plane_rms_mm')
            if k in metrics})
    return summary


def schema(name):
    if name=='prepare_grasp_preview':
        p={'snapshot_id':{'type':'string'},'camera_name':{'type':'string','enum':['d415','d435']},
           'object_id':{'type':'string','enum':['red_cube']},'strategy':{'type':'string','enum':['top_down','side','oblique','auto']},
           'bbox_1000':{'type':'array','description':'Ordered [x_min, y_min, x_max, y_max], normalized to 0..1000 using image width and height; select the full visible target object. x_min < x_max and y_min < y_max.','items':{'type':'number','minimum':0,'maximum':1000},'minItems':4,'maxItems':4}}
    else:p={'preview_id':{'type':'string'},'candidate_id':{'type':'string'},'planning_scenario':{'type':'string','enum':['recorded_scene','post_open_feedback'],'default':'recorded_scene','description':'post_open_feedback is allowed only for post_open_observation replay and uses the explicitly logged, rounded historical gripper position, not current or same-frame measurement.'}}
    required = [k for k in p if k!='bbox_1000'] if name=='prepare_grasp_preview' else ['preview_id','candidate_id']
    if name == 'prepare_grasp_preview':
        p['camera_name']['enum'].append('auto')
        p['camera_regions'] = {'type':'object','additionalProperties':False,
            'properties':{c:{'type':'object','required':['bbox_1000'],'additionalProperties':False,
                'properties':{'bbox_1000':deepcopy(p['bbox_1000'])}}
                for c in ('d415','d435')},
            'description':'Per-camera target regions from this snapshot. Required for auto; never reuse pixel coordinates across cameras. An omitted camera remains explicitly unassessed.'}
        p['preferred_camera']={'type':'string','enum':['d415','d435'],
            'description':'Optional Agent preference; used only if that camera passes original geometry checks. No forced fusion or new disagreement threshold.'}
        p['calibration_mode'] = {'type': 'string', 'enum': ['sealed_replay', 'historical_reference_diagnostic'],
            'description': 'Normally omit: live uses operator-approved working calibration; replay keeps sealed transforms. Explicit historical diagnostic remains available. No mode grants execution clearance.'}
        p['support_region_1000'] = dict(deepcopy(p['bbox_1000']), description=(
            'Optional clear tabletop patch separate from the target, same image, '
            '[xmin,ymin,xmax,ymax] normalized 0..1000. Pair with support_reason.'))
        p['support_reason'] = {'type':'string','minLength':1,'maxLength':2048,
            'description':'Visual evidence for flat support on that tabletop. Omit both support fields when uncertain.'}
        for region in p['camera_regions']['properties'].values():
            for key in ('support_region_1000','support_reason'):
                region['properties'][key] = deepcopy(p[key])
    result={'type':'object','properties':p,'required':required,'additionalProperties':False}
    if name=='prepare_grasp_preview':
        result['allOf']=[{
            'if':{'properties':{'camera_name':{'const':'auto'}},'required':['camera_name']},
            'then':{'required':['camera_regions'],'not':{'anyOf':[
                {'required':['support_region_1000']},{'required':['support_reason']}] }},
            'else':{'required':['bbox_1000']}}]
    return result


def camera_transforms(SerialChainKinematics,np,yaml):
    model = SerialChainKinematics.from_urdf_file(SEALED/'generated/v10_bimanual_stock_gravity.urdf','right')
    hand_path=SEALED/'results/EASG-E03/new_handeye_20261127/candidate_hand.yaml'
    hand=np.asarray(yaml.safe_load(hand_path.read_text())['calibration']['T_ee_camera']['matrix'])
    shift=np.eye(4);shift[2,3]=-.067
    hand=shift@hand
    boards=SEALED/'results/gpt_agent_api_review/gpt_6_2_sol/current_dual_board_1795934933'
    board=json.loads((boards/'result.json').read_text())['rows'][0]
    q=json.loads((boards/'pair_0/d435.json').read_text())['joint_state']['position']
    base_camera=model.forward(q)@hand@np.linalg.inv(np.asarray(board['comparison']['T_d415_d435_current_board']))
    return model,hand,base_camera


class CameraCalibration:
    """Pinned extrinsics and FK. No candidate generator or task context."""
    def __init__(self):
        import numpy as np
        import yaml
        sys.path.insert(0,str(ROOT/'src'))
        path = 'controllers/serial_chain_kinematics.py'
        validate_geometry_source(path,(ROOT/'src'/path).read_bytes(),(SEALED/'src'/path).read_bytes(),{})
        from controllers.serial_chain_kinematics import SerialChainKinematics
        self.model,self.hand,self.base_camera = camera_transforms(SerialChainKinematics,np,yaml)

    def calibration_reference(self, frame):
        camera = frame.get('camera_name')
        serials = {'d415': '035622061159', 'd435': '216322071123'}
        actual = frame.get('components', {}).get('image', {}).get('camera_serial')
        paths = [SEALED/'generated/v10_bimanual_stock_gravity.urdf',
                 SEALED/'results/EASG-E03/new_handeye_20261127/candidate_hand.yaml',
                 SEALED/'results/gpt_agent_api_review/gpt_6_2_sol/current_dual_board_1795934933/result.json',
                 SEALED/'results/gpt_agent_api_review/gpt_6_2_sol/current_dual_board_1795934933/pair_0/d435.json']
        return {'source': 'sealed_baseline_calibration_reference',
            'camera_serial_matches': actual == serials.get(camera),
            'expected_camera_serial': serials.get(camera), 'actual_camera_serial': actual,
            'source_files_sha256': {str(p.relative_to(SEALED)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
            'base_frame': self.model.base_link, 'tcp_frame': self.model.tip_link,
            'hand_eye_convention': 'T_base_camera = FK(snapshot q) @ TransZ(-0.067m) @ T_ee_camera for D435',
            'd415_convention': 'Historical fixed camera chain derived from common-board row0; not current calibration verification',
            'extrinsics_independently_verified': False, 'current_mount_unchanged_verified': False,
            'usable_as_current_verified_extrinsics': False,
            'scene_reference': {'source': 'sealed historical scene_before.txt; not a read of current production scene',
                'path': str(SESSION/'scene_before.txt'),
                'sha256': hashlib.sha256((SESSION/'scene_before.txt').read_bytes()).hexdigest(),
                'preserved_object_ids': ['front_table', 'right_d435_bracket_envelope'],
                'current_scene_verified': False},
            'ready_for_execution': False}

    def working_calibration(self, frame):
        """Approved experimental use is distinct from independent accuracy validation."""
        path = ROOT/'integrations/codex_openarm_mcp/working_calibration.json'
        try:
            config = json.loads(path.read_text())
            if config.get('experiment_use_approved') is not True:
                return None, 'working_calibration_not_approved'
            reference = self.calibration_reference(frame)
            if config.get('source_files_sha256') != reference['source_files_sha256']:
                return None, 'working_calibration_source_mismatch'
            if not reference['camera_serial_matches']:
                return None, 'camera_serial_mismatch'
            return {**reference, 'working_configuration': config,
                    'approved_for_experiment': True,
                    'mount_confirmation': config['mount_confirmation']}, None
        except (OSError, ValueError, KeyError):
            return None, 'working_calibration_missing_or_invalid'

class GraspPreview(CameraCalibration):
    def __init__(self,store):
        self.store=store
        self.cv2,self.np,self.preview,self.model,self.hand,self.base_camera=preload_geometry()
        self.previews={}
        self.request_cache={}
        sys.path.insert(0, str(ROOT/'integrations/codex_openarm_mcp/offline'))
        from support_pose import compare_observed_support
        from perception.cube50_pose import estimate_tabletop_cube50, estimate_top_square_orientation, upward_table_plane
        from planning.object_grasp import mask_surface
        from planning.grasp_frames import grasp_candidates
        self.compare_support = compare_observed_support
        self.make_candidates = grasp_candidates

    def call(self,name,args):
        if name!='prepare_grasp_preview':return self._call(name,args)
        if not hasattr(self,'request_cache'):return self._call(name,args)
        if type(args) is not dict or set(schema(name)['required'])-set(args) or set(args)-set(schema(name)['properties']):
            return self._call(name,args)
        configuration=ROOT/'integrations/codex_openarm_mcp/working_calibration.json'
        configuration_hash=hashlib.sha256(configuration.read_bytes()).hexdigest() if configuration.exists() else None
        key=json.dumps({'arguments':args,'working_calibration_sha256':configuration_hash,'generator_sha256':hashlib.sha256((ROOT/'src/planning/grasp_frames.py').read_bytes()).hexdigest()},sort_keys=True)
        saved=self.request_cache.get(key)
        if saved and saved.get('preview_id') in self.previews:
            self.store.get(args['snapshot_id'])
            return {**deepcopy(saved),'reused_preview':True}
        result=self._call(name,args)
        if result.get('candidate_generated') and result.get('preview_id') in self.previews:
            if len(self.request_cache)>=16:self.request_cache.pop(next(iter(self.request_cache)))
            self.request_cache[key]=deepcopy(result)
        return result

    def _call(self,name,args):
        if name not in TOOLS or type(args) is not dict:
            raise AdapterError('invalid_arguments','Invalid grasp preview arguments.')
        expected=set(schema(name)['properties'])
        missing=set(schema(name)['required'])-set(args)
        if missing:
            raise AdapterError('invalid_arguments','Missing required fields: '+', '.join(sorted(missing))+('. Single camera additionally needs bbox_1000; auto needs camera_regions.' if name=='prepare_grasp_preview' else ''))
        if set(args)-expected:
            raise AdapterError('invalid_arguments','Unexpected grasp preview arguments.')
        if name=='check_grasp_plan':return self.check(args)
        if args['camera_name']=='auto':return self.dual(args)
        if 'bbox_1000' not in args:
            raise AdapterError('invalid_arguments','Single-camera preview requires bbox_1000; auto uses camera_regions.<camera>.bbox_1000.')
        if 'camera_regions' in args or 'preferred_camera' in args:
            raise AdapterError('invalid_arguments','Per-camera regions/preference require camera_name=auto.')
        np=self.np;camera=args['camera_name']
        if camera not in ('d415','d435') or args['object_id']!='red_cube' or args['strategy'] not in ('top_down','side','oblique','auto'):
            raise AdapterError('invalid_arguments','Unsupported camera, target profile or strategy.')
        box=args['bbox_1000']
        if args.get('calibration_mode', 'sealed_replay') not in ('sealed_replay', 'historical_reference_diagnostic'):
            raise AdapterError('invalid_arguments', 'Unknown calibration mode.')
        if (type(box) is not list or len(box)!=4 or any(type(v) not in (int,float) or not np.isfinite(v) or not 0<=v<=1000 for v in box)
            or box[0]>=box[2] or box[1]>=box[3]):
            raise AdapterError('invalid_arguments','bbox_1000 must be [x_min,y_min,x_max,y_max] normalized to 0..1000, with x_min<x_max and y_min<y_max.')
        snap=self.store.get(args['snapshot_id']);frame=snap['frames'].get(camera,{})
        body={'valid':True,'source':frame.get('source'),'snapshot_id':snap['snapshot_id'],
              'revision':frame.get('revision'),'camera_name':camera,'strategy':args['strategy'],
              'candidate_generated':False,'geometry_validated':False,'motion_plan_validated':False,
              'ready_for_execution':False,'execution_authorized':False,'candidates':[],
              'failure_type':None,'blockers':[], 'hardware_actions':0,'production_scene_writes':0}
        parts=frame.get('components',{})
        body.update(cache_age_seconds=snap['cache_age_seconds'],analysis_usable=True,
                    requires_execution_revalidation=True,
                    evidence_scope='captured_RGBD_geometry_hypothesis_not_current_execution_state')
        if not frame.get('depth_bytes') or not parts.get('rgbd_metadata'):body['blockers'].append('rgbd_missing')
        if not parts.get('joint_state'):body['blockers'].append('robot_state_missing')
        if frame.get('pairing')!='legacy_rgbd_joint_timestamp_checked':body['blockers'].append('rgbd_robot_pairing_unverified')
        # Default live geometry uses the pinned operator-approved working configuration.
        # Explicit replay and historical diagnostics preserve their original semantics.
        live_diagnostic = frame.get('source') == 'robot_bridge' and args.get('calibration_mode') == 'historical_reference_diagnostic'
        working = None
        working_error = None
        if frame.get('source') == 'robot_bridge' and 'calibration_mode' not in args:
            working, working_error = self.working_calibration(frame)
        if frame.get('source')!='replay' and not live_diagnostic and not working:
            body['blockers'].append(working_error or 'current_camera_extrinsics_missing')
            reference=self.calibration_reference(frame)
            body['calibration_options']={
                'current_verified_registry_available':False,
                'historical_reference_available':reference['camera_serial_matches'],
                'explicit_mode':'historical_reference_diagnostic',
                'reference':reference,
                'meaning':'Default live call does not implicitly apply historical extrinsics. The existing explicit historical_reference_diagnostic mode can calculate an unverified geometry hypothesis from this same snapshot when that historical calibration is within the supervised experiment scope. It is not a replacement calibration, does not mark extrinsics verified and does not grant execution permission. Original complete program preparation and all runtime checks remain required.',
                'next_step':'Evaluate the reference provenance and experiment scope. If applicable, explicitly select the existing mode with your current ROI/strategy; otherwise report the specific calibration gap. Changing cameras alone cannot repair this mode-selection rejection.'}
        if live_diagnostic or working:
            reference = self.calibration_reference(frame)
            if not reference['camera_serial_matches']:body['blockers'].append('camera_serial_mismatch')
            if not frame.get('robot_evidence', {}).get('gripper'):body['blockers'].append('same_message_gripper_evidence_missing')
        if body['blockers']:
            body['failure_type']='observation_or_calibration_insufficient';return body
        q=parts['joint_state']['position'];tcp=self.model.forward(q)
        transform=self.base_camera if camera=='d415' else tcp@self.hand
        meta=parts['rgbd_metadata'];intr=meta['intrinsics']
        depth=np.frombuffer(frame['depth_bytes'],dtype='<f4').reshape(intr['height'],intr['width'])
        image=self.cv2.imdecode(np.frombuffer(frame['image_bytes'],np.uint8),self.cv2.IMREAD_COLOR)
        from .scene_grasp import tool_config
        from scene.target_box import LEGACY_SIDE_M
        cfg=dict(tool_config(),perception_profile='red_cube_50mm',profile_target_ids=['red_cube'],
                 object_height_m=LEGACY_SIDE_M,object_dimensions_m=[LEGACY_SIDE_M]*3)
        result=self.preview(image,depth,meta,{'target_id':'red_cube','bbox_1000':box,'shape_hint':'box',
              'grasp_mode':args['strategy']},cfg,revision=frame['revision'],camera_to_base=transform,
              current_tcp=tcp,geometry_verified=False)
        for candidate in result['candidates']:candidate['pose_estimate_kind']='raw'
        support = {'accepted': False, 'rejection_reasons': ['support_region_or_visual_relation_not_provided']}
        requested = 'support_region_1000' in args or 'support_reason' in args
        if requested:
            support['rejection_reasons'] = ['target_surface_unavailable']
            table_box = args.get('support_region_1000'); reason = args.get('support_reason')
            if (type(table_box) is not list or len(table_box) != 4
                or any(type(v) not in (int, float) or not np.isfinite(v) or not 0 <= v <= 1000 for v in table_box)
                or table_box[0] >= table_box[2] or table_box[1] >= table_box[3]
                or type(reason) is not str or not 0 < len(reason.strip()) <= 2048):
                raise AdapterError('invalid_arguments', 'Support requires an ordered table region and visual relation reason.')
            if result.get('surface'):
                try:
                    support = self.compare_support(result['surface'], image, depth, meta, transform,
                        box, table_box, revision=frame['revision'], reason=reason,
                        target_top_polygon_px=result.get('recovered_top',{}).get('polygon_px'))
                    if support['accepted']:
                        extra, _ = self.make_candidates(support['support_surface'], cfg, tcp, args['strategy'])
                        for candidate in result['candidates']:candidate['pose_estimate_kind'] = 'raw'
                        for candidate in extra:candidate['pose_estimate_kind'] = 'support_constrained'
                        result['candidates'].extend(extra)
                except (ValueError, KeyError, TypeError, np.linalg.LinAlgError) as error:
                    support = {'accepted': False, 'rejection_reasons': [str(error)]}
        pid=uuid4().hex
        for i,c in enumerate(result['candidates']):c['candidate_id']=pid+':'+str(i)
        body.update(support_summary=support_summary(result['candidates'], support, requested),
            preview_id=pid,geometry_evidence=result,candidates=result['candidates'],
            support_comparison=support,
            candidate_generated=bool(result['candidates']),blockers=result.get('blockers',[]),
            failure_type=None if result['candidates'] else 'geometry_evidence_insufficient',
            geometry_reason=result.get('reason'),
            failure_scope=None if result['candidates'] else 'perception_before_strategy_generation',
            available_rgbd_cameras=[c for c,f in snap['frames'].items() if f.get('depth_bytes') and f.get('components',{}).get('joint_state')],
            replay_case_id=frame.get('replay_case_id'),
            observation_received_unix_ns=parts['image'].get('received_unix_ns'),
            available_planning_scenarios=['recorded_scene','post_open_feedback'] if frame.get('replay_case_id')=='post_open_observation' else ['recorded_scene'],
            artifact_kind=('current_observation_experiment_working_calibration' if working else 'current_observation_unverified_calibration_diagnostic' if live_diagnostic else 'immutable_replay_geometry_preview'),
            calibration_reference=working or (self.calibration_reference(frame) if live_diagnostic else None),
            provenance={'base_frame':'openarm_body_link0','tcp_frame':'openarm_right_hand_tcp',
              'grasp_geometry_policy':('opposing_box_faces_v2' if result['candidates'] and all(
                  c.get('face_alignment',{}).get('policy')=='opposing_box_faces_v2' for c in result['candidates'])
                  else 'legacy_or_no_face_aligned_candidates'),
              'grasp_generator_sha256':hashlib.sha256((ROOT/'src/planning/grasp_frames.py').read_bytes()).hexdigest(),
              'sealed_grasp_generator_sha256':hashlib.sha256((SEALED/'src/planning/grasp_frames.py').read_bytes()).hexdigest(),
              'T_base_camera':transform.tolist(),'T_base_tcp_from_encoder_fk':tcp.tolist(),
              'fk_source':'sealed URDF + this frame right seven joint positions; not external TCP measurement',
              'camera_transform_source':'sealed 20261127 hand-eye + session common-board row0; historical unverified chain',
              'extrinsics_independently_verified':False,'contact_offset_source':'sealed URDF-derived 13.4202646484mm, not physical measurement',
              'stage_distances_source':'sealed scripts/preview_session_board_grasp.py preview settings, not execution requests',
              'observation_source_files':frame.get('sealed_source_files',{})})
        if len(self.previews)>=8:self.previews.pop(next(iter(self.previews)))
        self.previews[pid]=(deepcopy(body),q)
        if live_diagnostic or working:
            # Keep exact matrices in the immutable private artifact. Sending
            # the same 72 candidates twice inflated the model context and aged
            # the snapshot before the next call. This is serialization only.
            body = deepcopy(body)
            body['geometry_evidence'].pop('candidates', None)
            fields = ('candidate_id', 'pose_estimate_kind', 'strategy', 'approach_tilt_deg',
                      'yaw_variant_deg', 'approach_azimuth_deg', 'tool_roll_deg',
                      'rotation_change_rad', 'opening_check',
                      'object_width_m', 'jaw_clearance_per_side_m', 'face_alignment', 'yaw_reference')
            body['candidates'] = [{k: candidate[k] for k in fields if k in candidate}
                                  for candidate in body['candidates']]
            from .table_evidence import preview_gaps
            body['finger_table_model'], gaps = preview_gaps(self, result['candidates'])
            for candidate, gap in zip(body['candidates'], gaps):
                candidate['nominal_grasp_table_mm'] = gap
            body['candidate_details'] = 'Compact strategy summaries; exact six-dimensional poses retained server-side and returned for the selected candidate by check_grasp_plan.'
        return body

    def dual(self,args):
        """Reuse the original camera selector, retaining each camera's evidence.

        No world-scene changes, pose averaging or calibration promotion. A camera
        without a target ROI is not silently declared to have observed the target.
        """
        from planning.object_grasp import camera_evidence
        regions=args.get('camera_regions')
        if (type(regions) is not dict or not regions or set(regions)-{'d415','d435'}
            or args.get('preferred_camera') not in (None,'d415','d435')):
            raise AdapterError('invalid_arguments','auto requires camera_regions for at least one observed target.')
        if 'support_region_1000' in args or 'support_reason' in args:
            raise AdapterError('invalid_arguments','auto support patches must be per-camera, not shared pixel coordinates.')
        snap=self.store.get(args['snapshot_id']);results={};geometries={};evidence={}
        for camera in ('d415','d435'):
            frame=snap['frames'].get(camera)
            evidence[camera]={'observed':frame is not None,'target_assessed':camera in regions,
                'revision':frame.get('revision') if frame else None,
                'source':frame.get('source') if frame else None,'candidate_generated':False}
            if camera not in regions:
                evidence[camera]['reason']='target_region_not_provided';continue
            region=regions[camera]
            if (type(region) is not dict or 'bbox_1000' not in region
                or set(region)-{'bbox_1000','support_region_1000','support_reason'}):
                raise AdapterError('invalid_arguments','Invalid per-camera region.')
            request={k:v for k,v in args.items() if k not in ('camera_regions','preferred_camera')}
            request.update(region,camera_name=camera)
            result=self.call('prepare_grasp_preview',request);results[camera]=result
            geometries[camera]=result.get('geometry_evidence',{})
            evidence[camera].update(candidate_generated=result['candidate_generated'],preview_id=result.get('preview_id'),
                failure_type=result.get('failure_type'),blockers=result.get('blockers',[]),
                support_summary=deepcopy(result.get('support_summary')),
                geometry=deepcopy(result.get('geometry_evidence')),
                support_comparison=deepcopy(result.get('support_comparison')),
                provenance=deepcopy(result.get('provenance')))
        comparison=camera_evidence(geometries,preferred=args.get('preferred_camera'))
        selected=comparison['selected_camera']
        result=deepcopy(results[selected] if selected else next(iter(results.values())))
        if not selected:
            result.update(candidate_generated=False,failure_type='no_camera_with_usable_geometry',candidates=[])
        result['dual_camera_evidence']={'requested_mode':'auto','selected_camera':selected,
            'per_camera':evidence,'comparison':comparison,'point_cloud_fusion_performed':False,
            'cross_camera_synchronized':False,
            'selection_source':'planning.object_grasp.camera_evidence',
            'interpretation':'One usable camera can provide geometry; the other retains independent local/global evidence. Disagreement is reported, never averaged or treated as verified calibration.'}
        projections={}
        if selected:
            # Baseline pattern: project the primary surface into the other RGB
            # view for visual inspection. This is a prediction, not a match or
            # depth fusion, and does not make the hand-eye chain verified.
            surface=geometries[selected]['surface']
            for camera,frame in snap['frames'].items():
                if camera==selected or camera not in ('d415','d435'):continue
                try:
                    parts=frame['components'];intr=parts['rgbd_metadata']['intrinsics']
                    tcp=self.model.forward(parts['joint_state']['position'])
                    transform=self.base_camera if camera=='d415' else tcp@self.hand
                    points=self.np.asarray(surface['footprint_base_m'])
                    local=(points-transform[:3,3])@transform[:3,:3]
                    if self.np.any(local[:,2]<=0):raise ValueError('primary_surface_behind_camera')
                    pixels,_=self.cv2.projectPoints(local,self.np.zeros(3),self.np.zeros(3),
                        self.np.array([[intr['fx'],0,intr['ppx']],[0,intr['fy'],intr['ppy']],[0,0,1.]]),
                        self.np.asarray(intr.get('coeffs',[0.]*5),dtype=float))
                    projections[camera]={'predicted_top_corners_px':pixels.reshape(-1,2).tolist(),
                        'revision':frame.get('revision'),'source_camera':selected,
                        'visual_correspondence_verified':False,'extrinsics_independently_verified':False}
                except (KeyError,ValueError,TypeError):
                    projections[camera]={'available':False,'reason':'projection_inputs_unavailable_or_invalid'}
        result['dual_camera_evidence']['primary_projection_into_other_view']=projections
        if result.get('preview_id'):
            saved,q=self.previews[result['preview_id']]
            saved['dual_camera_evidence']=deepcopy(result['dual_camera_evidence'])
        return result

    def check(self,args):
        if getattr(self,'diagnostic_unavailable',False):
            return {'valid':False,'failure_type':'isolated_moveit_unavailable',
                    'diagnostic_retry_suppressed':True,'motion_plan_validated':False,
                    'ready_for_execution':False,'hardware_actions':0,'production_scene_writes':0,
                    'next_step':'Use production prepare_skill_execution; restart MCP only after restoring the optional diagnostic host.'}
        if type(args['preview_id']) is not str or args['preview_id'] not in self.previews:
            raise AdapterError('preview_not_found','Preview is unavailable or evicted.')
        preview,q=self.previews[args['preview_id']]
        snap=self.store.get(preview['snapshot_id'])
        base={'valid':True,'source':'isolated_moveit','preview_id':args['preview_id'],
              'candidate_id':args['candidate_id'],'snapshot_id':preview['snapshot_id'],'revision':preview['revision'],
              'geometry_validated':False,'motion_plan_validated':False,'ready_for_execution':False,
              'execution_authorized':False,'hardware_actions':0,'production_scene_writes':0}
        base.update(snapshot_cache_expired=snap['cache_expired'],snapshot_cache_age_seconds=snap['cache_age_seconds'],
                    evidence_validity='immutable_replay_artifact_not_current_robot_state')
        live = preview.get('source') == 'robot_bridge' and preview.get('artifact_kind') in ('current_observation_unverified_calibration_diagnostic', 'current_observation_experiment_working_calibration')
        base.update(analysis_usable=True,requires_execution_revalidation=True,
                    age_exceeds_advisory_window=snap.get('age_exceeds_advisory_window',False))
        if not live and (preview.get('source')!='replay' or preview.get('artifact_kind')!='immutable_replay_geometry_preview'):
            return {**base,'failure_type':'non_replay_artifact_rejected'}
        # Numerical cache TTL is unchanged. Already generated replay artifacts are
        # checked against their sealed sources, never admitted as live evidence.
        sources=preview['provenance'].get('observation_source_files',{})
        if not live and not sources:return {**base,'failure_type':'replay_source_manifest_missing'}
        for name,digest in sources.items():
            path=(SESSION/name).resolve()
            if not path.is_relative_to(SESSION.resolve()) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
                return {**base,'failure_type':'replay_source_manifest_mismatch'}
        scenario=args.get('planning_scenario','recorded_scene')
        if scenario not in preview['available_planning_scenarios']:
            return {**base,'failure_type':'planning_scenario_observation_mismatch'}
        candidates=[c for c in preview['candidates'] if c['candidate_id']==args['candidate_id']]
        if not candidates:return {**base,'failure_type':'candidate_not_found'}
        candidate=candidates[0]
        base['selected_candidate'] = deepcopy(candidate)
        if not candidate.get('key_tcp_poses'):return {**base,'failure_type':'tcp_contact_geometry_missing'}
        surface=(preview['support_comparison']['support_surface'] if candidate.get('pose_estimate_kind') == 'support_constrained'
                 else preview['geometry_evidence']['surface']);np=self.np
        z=np.array(surface['normal_base']);x=np.array(surface['major_axis_base']);y=np.cross(z,x)
        obj=np.eye(4);obj[:3,:3]=np.c_[x,y,z];obj[:3,3]=np.array(surface['top_center_base_m'])-z*.025
        data={'poses':candidate['key_tcp_poses'],'right_positions':q,'object_pose_base':obj.tolist(),'planning_scenario':scenario,'replay_case_id':preview['replay_case_id'],'observation_received_unix_ns':preview['observation_received_unix_ns']}
        if live:
            frame = snap['frames'][preview['camera_name']]
            gripper = frame.get('robot_evidence', {}).get('gripper')
            if not gripper:return {**base, 'failure_type': 'same_message_gripper_evidence_missing'}
            plane = preview['support_comparison'].get('same_frame_table_plane')
            if not plane:return {**base, 'failure_type': 'same_frame_support_plane_missing'}
            data.update(planning_scenario='live_observation', live_context={
                'revision': preview['revision'], 'gripper': gripper, 'table_plane': plane,
                'extrinsics_independently_verified': False, 'left_arm_state': None})
            base.update(evidence_validity='captured_snapshot_diagnostic_unverified_extrinsics_and_left_state_requires_execution_revalidation',
                        pose_estimate_kind=candidate.get('pose_estimate_kind', 'raw'))
        payload=json.dumps(data,allow_nan=False).encode()
        connection=None
        try:
            with isolated_plan_scope():
                connection=http.client.HTTPConnection('127.0.0.1',18766,timeout=60)
                connection.request('POST','/check',body=payload,headers={'Content-Type':'application/json','Connection':'close'})
                response=connection.getresponse()
                if response.status!=200:raise AdapterError('isolated_planner_http_error','Isolated planner rejected request.')
                if response.getheader('Content-Type','').split(';')[0] != 'application/json':
                    raise AdapterError('invalid_planner_response','Expected JSON from isolated planner.')
                chunks=[];size=0;deadline=time.monotonic()+60
                while True:
                    remaining=deadline-time.monotonic()
                    if remaining<=0:raise TimeoutError()
                    if connection.sock:connection.sock.settimeout(remaining)
                    chunk=response.read1(min(65536,2*1024*1024+1-size))
                    if not chunk:break
                    chunks.append(chunk);size+=len(chunk)
                    if size>2*1024*1024:raise AdapterError('planner_response_too_large','Planning response exceeds limit.')
                raw=b''.join(chunks)
                result=json.loads(raw)
                if type(result) is not dict or result.get('source')!='isolated_moveit' or result.get('domain_id')!=73 or result.get('namespace')!='/openarm_mcp_planning' or result.get('ready_for_execution') is not False or result.get('hardware_actions')!=0 or result.get('production_scene_writes')!=0:
                    raise AdapterError('invalid_planner_response','Invalid isolated planner provenance.')
            required_segments=('to_pregrasp','pregrasp_to_grasp','grasp_to_lift')
            segments=result.get('segments',{})
            complete=all(type(segments.get(name)) is dict and segments[name].get('path_validated') is True for name in required_segments)
            result['motion_plan_validated']=bool(result.get('motion_plan_validated') is True and complete)
            if not complete and not result.get('failure_type'):result['failure_type']='remaining_paths_not_validated'
            for row in result.get('goals',{}).values():
                values=row.get('joint_positions')
                if values:
                    ordered=self.np.array([values[n] for n in self.model.joint_names])
                    row['joint_limits_validated']=bool(self.np.all(ordered>=self.model.lower_bounds) and self.np.all(ordered<=self.model.upper_bounds))
                    if not row['joint_limits_validated']:
                        result['motion_plan_validated']=False;result['failure_type']='joint_limits_failed'
            if result.get('motion_plan_validated'):
                goals=result.get('goals',{})
                result['motion_plan_validated']=all(goals.get(name,{}).get('ik_error_code')==1 and goals.get(name,{}).get('joint_limits_validated') is True for name in ('pregrasp','grasp','lift'))
                if not result['motion_plan_validated']:result['failure_type']='joint_or_ik_evidence_incomplete'
            return {**base,'planning':result,'motion_plan_validated':result.get('motion_plan_validated') is True,
                    'failure_type':result.get('failure_type'),'planning_scope':'historical_scene_hypothesis_private_domain73'}
        except TimeoutError:
            return {**base,'failure_type':'isolated_moveit_timeout'}
        except (OSError,ValueError,http.client.HTTPException):
            self.diagnostic_unavailable=True
            return {**base,'failure_type':'isolated_moveit_unavailable'}
        finally:
            if connection:connection.close()
