"""Synthetic geometry and pure Agent/Mock integration; never hardware I/O."""
import base64,copy,json,zlib
from dataclasses import replace
from datetime import datetime,timezone
from types import SimpleNamespace
import cv2,numpy as np,pytest
from planning.grasp_frames import tool_rotation,contact_offset,topdown_candidates
from planning.object_grasp import preview_object_grasp,camera_evidence
from openarm_agent.grasp_preparation import GraspPreparer,target_selection
from openarm_agent.observation_client import ObservationClient
from openarm_agent.visual_task import parse_decision,run_visual_task
from openarm_agent.schemas import Skill
from openarm_agent.mock_gateway import MockGateway


def fixture():
    h=w=200;depth=np.zeros((h,w),np.float32);depth[70:130,70:130]=.35
    image=np.full((h,w,3),200,np.uint8);mask=(depth>0).astype(np.uint8)
    meta={'intrinsics':{'width':w,'height':h,'fx':400.,'fy':400.,'ppx':100.,'ppy':100.,'coeffs':[0]*5},
          'depth_from_color':{'z_row':[0,0,1],'z_translation_m':0.},'color_timestamp_ms':1000.,
          'depth_timestamp_ms':1000.,'color_timestamp_domain':'timestamp_domain.global_time',
          'depth_timestamp_domain':'timestamp_domain.global_time','received_unix_ns':1_000_000_000}
    B=np.diag([1.,-1.,-1.,1.]);B[2,3]=.4
    cfg={'perception_profile':'surface_mask','object_height_m':.05,'object_dimensions_m':[.05,.05,.05],
         'pregrasp_clearance_above_top_m':.03,'lift_distance_m':.08,'approach_axis_tcp':[0,0,1],
         'closing_axis_tcp':[0,1,0],'base_frame':'base','contact_center':{'translation_tcp_m':[0,0,.01],
         'source':'urdf_derived','verified':True,'evidence':'theory'},'actual_inner_opening_m':.095,
         'horizontal_placement_uncertainty_m':.002,'minimum_jaw_clearance_m':.003}
    target={'target_id':'object_1','bbox_1000':[300,300,700,700],'shape_hint':'box','grasp_mode':'top_down'}
    return image,depth,meta,B,cfg,target,mask


def preview(**kw):
    image,d,meta,B,cfg,t,mask=fixture();cfg.update(kw.pop('config',{}));t.update(kw.pop('selection',{}))
    return preview_object_grasp(image,d,meta,t,cfg,revision='r1',camera_to_base=B,current_tcp=B,surface_mask=mask,**kw)


def test_surface_mask_no_colour_or_vlm_corners_needed():
    p=preview();assert p['status']=='preview',p
    assert len(p['candidates'])==4 and not p['execution_authorized']
    assert p['depth_evidence']['center_inside_support_hull']
    np.testing.assert_allclose(p['surface']['top_center_base_m'][:2],[-.0004375,.0004375],atol=.002)
    assert p['surface']['top_center_base_m'][2]==pytest.approx(.05,abs=1e-6)
    assert 'camera_to_base_geometry_unverified' in p['blockers']
    assert 'contact_center_not_independently_verified' in p['blockers']
    assert 'full_robot_path_and_finger_envelope_not_checked' in p['blockers']
    for c in p['candidates']:
        g=np.array(c['key_tcp_poses']['grasp']);contact=np.array(c['contact_centers_base_m']['grasp'])
        np.testing.assert_allclose(g[:3,3]+g[:3,:3]@[0,0,.01],contact)
        assert contact[2]==pytest.approx(.025,abs=1e-6)
        assert c['contact_centers_base_m']['pregrasp'][2]==pytest.approx(.08,abs=1e-6)
        assert c['opening_check']=='pass'


@pytest.mark.parametrize('mode',['handle','undetermined'])
def test_unsupported_strategy_is_explicit(mode):
    p=preview(selection={'grasp_mode':mode});assert p['status']=='observe'
    assert p['reason']=='grasp_mode_not_implemented'


@pytest.mark.parametrize('shape',['cylinder','elongated'])
def test_no_cube_geometry_for_other_primitives(shape):
    assert preview(selection={'shape_hint':shape})['reason']=='shape_geometry_not_implemented'


def test_no_missing_offset_as_zero_and_no_theory_promoted():
    p=preview(config={'contact_center':{}});assert p['status']=='preview'
    assert all(c['key_tcp_poses'] is None for c in p['candidates'])
    _,info=contact_offset({'contact_center':{'translation_tcp_m':[0,0,.01342],
         'source':'urdf_derived','verified':True,'evidence':'not a measurement'}})
    assert info['verified'] is False
    _,info=contact_offset({'contact_center':{'translation_tcp_m':[0,0,.01],
         'source':'independent_validation','verified':True,'evidence':'synthetic test'}})
    assert info['verified'] is True


def test_measured_small_opening_is_not_full_open_assumption():
    p=preview(config={'actual_inner_opening_m':.03});assert all(c['opening_check']=='fail' for c in p['candidates'])
    assert 'actual_jaw_opening_not_supported' in p['blockers']


def test_generic_non_50mm_box():
    image,d,meta,B,cfg,t,mask=fixture();d[:]=0;d[60:140,80:120]=.32;mask=(d>0).astype(np.uint8)
    cfg.update(object_height_m=.08,object_dimensions_m=[.064,.032,.08]);t['bbox_1000']=[350,250,650,750]
    p=preview_object_grasp(image,d,meta,t,cfg,revision='other',camera_to_base=B,current_tcp=B,surface_mask=mask)
    assert p['status']=='preview',p
    assert p['surface']['top_center_base_m'][2]==pytest.approx(.08,abs=1e-6)
    assert p['candidates'][0]['contact_centers_base_m']['grasp'][2]==pytest.approx(.04,abs=1e-6)


def test_side_surface_cannot_be_accepted_for_low_rms_only():
    image,d,meta,B,cfg,t,mask=fixture();yy,xx=np.indices(d.shape);r=(xx-100)/400;mask[:]=0;mask[70:130,105:160]=1;d[:]=0;d[mask>0]=.02/r[mask>0];t['bbox_1000']=[500,300,850,700]
    p=preview_object_grasp(image,d,meta,t,cfg,revision='side',camera_to_base=B,current_tcp=B,surface_mask=mask)
    assert p['status']=='observe'


def test_timestamp_mismatch_and_empty_depth_reject():
    image,d,meta,B,cfg,t,mask=fixture();meta['depth_timestamp_ms']+=30
    p=preview_object_grasp(image,d,meta,t,cfg,revision='bad',camera_to_base=B,current_tcp=B,surface_mask=mask)
    assert p['reason']=='rgbd_timestamps_inconsistent'
    meta['depth_timestamp_ms']=1000.;d[:]=0
    assert preview_object_grasp(image,d,meta,t,cfg,revision='bad',camera_to_base=B,current_tcp=B,surface_mask=mask)['status']=='observe'


def test_arbitrary_tool_axes_and_degenerate_directions():
    R=tool_rotation([0,0,-1],[1,0,0],[1,0,0],[0,0,1])
    np.testing.assert_allclose(R@[1,0,0],[0,0,-1]);np.testing.assert_allclose(R@[0,0,1],[1,0,0])
    assert np.linalg.det(R)==pytest.approx(1)
    with pytest.raises(ValueError):tool_rotation([0,0,-1],[0,0,1],[0,0,1],[0,1,0])


def test_camera_switch_does_not_require_both_views_and_never_averages():
    a=preview();b=copy.deepcopy(a);b['surface']['top_center_base_m'][2]+=.011
    p=camera_evidence({'d435':a,'d415':{'status':'observe'}},preferred='d415')
    assert p['selected_camera']=='d435'
    p=camera_evidence({'d435':a,'d415':b},preferred='d415',comparison_tolerance_m=.005)
    assert p['selected_camera']=='d415' and p['cross_camera_status']=='inconsistent'
    assert p['position_disagreements_m'][0]['norm_m']==pytest.approx(.011)
    assert 'fused_center' not in p and not p['execution_authorized']
    b['target_id']='different'
    with pytest.raises(ValueError):camera_evidence({'a':a,'b':b})


def packet():
    image,d,meta,B,cfg,t,mask=fixture();ok,jpeg=cv2.imencode('.jpg',image);assert ok
    return {'revision':'rgbd:r1','image':{'received_unix_ns':1_000_000_000,'camera_timestamp_ms':1000.,
        'camera_id':'d435','encoding':'jpeg','data_base64':base64.b64encode(jpeg).decode()},
        'joint_state':{'stamp_ns':1_000_000_000,'name':[f'j{i}' for i in range(7)],'position':[0.]*7},
        'rgbd':meta,'depth_m_f32le_zlib_base64':base64.b64encode(zlib.compress(d.tobytes())).decode()}


def test_old_rgb_contract_and_same_response_depth():
    p=packet();client=ObservationClient(rgbd=True,fk=lambda q:{'T_base_tcp':fixture()[3].tolist()});s=client._snapshot(p)
    assert s.revision=='rgbd:r1' and len(s.depth_images['d435'])==200*200*4
    assert s.robot_state['rgbd']['d435']['snapshot_revision']==s.revision
    assert ObservationClient()._snapshot(p).depth_images=={}
    p['rgbd']['received_unix_ns']+=1
    with pytest.raises(ValueError,match='unpaired'):client._snapshot(p)


@pytest.mark.parametrize('change',['length','trailing','revision','time'])
def test_bad_rgbd_payload_and_revision_reject(change):
    p=packet()
    if change=='length':p['depth_m_f32le_zlib_base64']=base64.b64encode(zlib.compress(b'x'*5)).decode()
    if change=='trailing':p['depth_m_f32le_zlib_base64']=base64.b64encode(zlib.compress(b'x'*(200*200*4))+b'trailing').decode()
    if change=='revision':p['revision']=''
    if change=='time':p['rgbd']['depth_timestamp_ms']+=30
    with pytest.raises(ValueError):ObservationClient(rgbd=True)._snapshot(p)


def answer(skill, box=None):
    return dict(skill=skill,target_id='object_1',visible=True,center_1000=None,reason='synthetic',
                bbox_1000=box,shape_hint='box',grasp_mode='top_down')


def test_coarse_selection_accepts_no_center_but_not_model_robot_xyz():
    a=answer('prepare_grasp',[300,300,700,700]);skill,center=parse_decision(a,[Skill.PREPARE_GRASP],'object_1',coarse_target=True)
    assert skill is Skill.PREPARE_GRASP and center is None
    with pytest.raises(ValueError):parse_decision({**a,'delta_base_m':[1,0,0]},[Skill.PREPARE_GRASP],'object_1',coarse_target=True)
    with pytest.raises(ValueError):target_selection({**a,'bbox_1000':[700,300,300,700]})


def synthetic_source(camera):
    # Synthetic clock and pixels; no historical time reinterpretation here.
    p=packet();stamp=__import__('time').time_ns();p['revision']=str(stamp);p['image'].update(camera_id=camera,received_unix_ns=stamp,camera_timestamp_ms=stamp/1e6)
    p['joint_state']['stamp_ns']=stamp;p['rgbd'].update(received_unix_ns=stamp,color_timestamp_ms=stamp/1e6,depth_timestamp_ms=stamp/1e6)
    return ObservationClient(camera=camera,rgbd=True,fk=lambda q:{'T_base_tcp':fixture()[3].tolist()})._snapshot(p)


def test_existing_agent_mock_to_coarse_geometry_end_to_end(tmp_path):
    _,_,_,B,cfg,_,mask=fixture()
    preparer=GraspPreparer(cfg,lambda s:{'T_base_camera':B,'verified':False,'source':'synthetic'},mask_provider=lambda s,t:mask)
    bridge=MockGateway(visual_observe=lambda phase,_:synthetic_source('d415' if phase=='global' else 'd435'),visual_target='object_1')
    class Backend:
        last_call={'model':'synthetic-stub'}
        answers=iter([answer('move_to_observation_pose'),answer('prepare_grasp',[300,300,700,700])])
        def complete(self,prompt,**kw):
            assert 'coarse OBJECT box' in prompt
            return next(self.answers),0
    result=run_visual_task('Pick object',bridge,Backend(),None,tmp_path/'mock',simulate=True,
                          target_id='object_1',grasp_preparer=preparer)
    assert result['outcome']=='grasp_preview',result
    assert [r.skill for r in bridge.visual_actions]==[Skill.MOVE_TO_OBSERVATION_POSE]
    assert result['cycles'][-1]['grasp_preview']['candidates']
    assert result['hardware_motion_calls']==0


def test_geometry_failures_are_fed_back_and_identical_view_is_bounded(tmp_path):
    bridge=MockGateway(visual_observe=lambda phase,_:synthetic_source('d435'),visual_target='object_1')
    class Preparer:
        def prepare(self,s,t):return {'status':'observe','revision':s.revision,'execution_authorized':False,'reason':'no_surface'}
    class Backend:
        last_call=None;count=0
        def complete(self,prompt,**kw):
            self.count+=1
            if self.count==2:assert 'no_surface' in prompt and 'view_change_required' in prompt
            return answer('prepare_grasp',[300,300,700,700]),0
    backend=Backend();r=run_visual_task('pick',bridge,backend,None,tmp_path/'bounded',simulate=True,
         target_id='object_1',initial_phase='local',grasp_preparer=Preparer())
    assert backend.count==2 and r['outcome']=='view_change_required'
    assert not bridge.visual_actions


def test_observation_camera_selection_changes_only_read_endpoint():
    c=ObservationClient(rgbd=True);opener=c.opener;c.select_camera('d415')
    assert c.url.endswith('/observation/global_rgbd') and c.opener is opener
    c.select_camera('d435');assert c.url.endswith('/observation/local_rgbd')
    with pytest.raises(ValueError):c.select_camera('d405')


def test_agent_can_return_from_local_failure_to_global_observation(tmp_path):
    bridge=MockGateway(visual_observe=lambda phase,_:synthetic_source('d415' if phase=='global' else 'd435'),visual_target='object_1')
    bridge.visual_phase='local'
    class Preparer:
        def prepare(self,s,t):return {'status':'observe','revision':s.revision,'execution_authorized':False,'reason':'gripper_occlusion'}
    class Backend:
        last_call=None
        answers=iter([answer('prepare_grasp',[300,300,700,700]),answer('observe_global'),answer('stop')])
        def complete(self,prompt,**kw):return next(self.answers),0
    r=run_visual_task('pick',bridge,Backend(),None,tmp_path/'camera_recovery',simulate=True,target_id='object_1',initial_phase='local',grasp_preparer=Preparer())
    assert [x['camera_id'] for x in r['cycles']]==['d435','d435','d415']
    assert not bridge.visual_actions and r['outcome']=='model_stop'


def test_snapshot_depth_binding_rejected_before_geometry():
    s=synthetic_source('d435');state=copy.deepcopy(s.robot_state);state['rgbd']['d435']['snapshot_revision']='other'
    p=GraspPreparer(fixture()[4],lambda s:{'T_base_camera':fixture()[3],'source':'test','verified':False})
    r=p.prepare(replace(s,robot_state=state),fixture()[5]);assert r['reason']=='rgbd_snapshot_revision_mismatch'


def test_unsupported_camera_clock_cannot_pair_with_robot_clock():
    p=packet();p['rgbd'].update(color_timestamp_domain='timestamp_domain.hardware_clock',depth_timestamp_domain='timestamp_domain.hardware_clock')
    with pytest.raises(ValueError):ObservationClient(rgbd=True)._snapshot(p)


def test_red_roi_can_recover_without_any_quadrilateral(monkeypatch):
    import planning.object_grasp as module
    image,d,meta,B,cfg,t,mask=fixture();image[mask>0]=[20,20,230]
    cfg.update(perception_profile='red_cube_50mm',profile_target_ids=['object_1'])
    def no_quad(*args):raise ValueError('occluded_quad')
    monkeypatch.setattr(module,'recover_top',no_quad)
    r=preview_object_grasp(image,d,meta,t,cfg,revision='red',camera_to_base=B,current_tcp=B)
    assert r['status']=='preview' and r['automatic_surface_mask'] is True,r
    assert r['recovery_attempts'][0]['reason']=='occluded_quad'
    assert 'polygon_px' not in r and len(r['candidates'])==4
    assert not r['execution_authorized']


def test_square_rotated_45deg_not_measured_as_its_diagonal():
    image,d,meta,B,cfg,t,mask=fixture();mask[:]=0
    cv2.fillConvexPoly(mask,np.array([[100,60],[140,100],[100,140],[60,100]],np.int32),1)
    d[:]=0;d[mask>0]=.35;t['bbox_1000']=[250,250,750,750]
    r=preview_object_grasp(image,d,meta,t,cfg,revision='diamond',camera_to_base=B,current_tcp=B,surface_mask=mask)
    assert r['status']=='preview',r
    assert r['surface']['length_m']==pytest.approx(.0495,abs=.001)
    assert r['surface']['width_m']==pytest.approx(.0495,abs=.001)


def test_wrong_object_not_sent_to_red_cube_geometry():
    assert preview(config={'perception_profile':'red_cube_50mm','profile_target_ids':['another']})['reason']=='object_profile_target_mismatch'


def test_multicamera_preparer_uses_available_view_not_other_cameras_box():
    _,_,_,B,cfg,target,mask=fixture();a=synthetic_source('d435');b=synthetic_source('d415')
    preparer=GraspPreparer(cfg,lambda s:{'T_base_camera':B,'source':'synthetic','verified':False},mask_provider=lambda s,t:mask)
    r=preparer.prepare_multicamera({'d435':a,'d415':b},{'d435':target},preferred='d415')
    assert r['camera_evidence']['selected_camera']=='d435' and not r['execution_authorized']
    assert r['camera_previews']['d415']['reason']=='target_not_selected_in_this_camera'
    assert 'selected_preview' in r


def test_multicamera_preparer_preserves_position_disagreement():
    _,_,_,B,cfg,target,mask=fixture();a=synthetic_source('d435');b=synthetic_source('d415')
    def geometry(s):
        t=B.copy()
        if s.camera_id=='d415':t[2,3]+=.011
        return {'T_base_camera':t,'source':'synthetic','verified':False}
    preparer=GraspPreparer(cfg,geometry,mask_provider=lambda s,t:mask)
    r=preparer.prepare_multicamera({'d435':a,'d415':b},{'d435':target,'d415':target},comparison_tolerance_m=.005)
    assert r['camera_evidence']['cross_camera_status']=='inconsistent'
    assert 'cross_camera_position_inconsistent' in r['selected_preview']['blockers']
    assert r['camera_evidence']['position_disagreements_m'][0]['norm_m']==pytest.approx(.011)


def refresh_frame(camera='d435', *, age_s=0,shift=0,empty=False,second=False,stamp_ns=None):
    p=packet();image=np.full((200,200,3),200,np.uint8)
    if not empty:image[70:130,70+shift:130+shift]=[20,20,230]
    if second:image[10:30,10:30]=[20,20,230]
    ok,jpeg=cv2.imencode('.jpg',image);assert ok
    stamp=(__import__('time').time_ns() if stamp_ns is None else stamp_ns)-int(age_s*1e9)
    p['revision']='frame:'+str(stamp)
    p['image'].update(camera_id=camera,camera_serial='serial-'+camera,received_unix_ns=stamp,
                      camera_timestamp_ms=stamp/1e6,data_base64=base64.b64encode(jpeg).decode())
    p['joint_state']['stamp_ns']=stamp
    p['rgbd'].update(received_unix_ns=stamp,color_timestamp_ms=stamp/1e6,depth_timestamp_ms=stamp/1e6)
    return ObservationClient(camera=camera,rgbd=True,fk=lambda q:{'frame_id':'base','T_base_tcp':fixture()[3].tolist()})._snapshot(p)


def refresh_policy():
    from openarm_agent.proposal_refresh import ProposalRefresher
    return ProposalRefresher({'perception_profile':'red_cube_50mm','profile_target_ids':['object_1']})


def refresh_answer(skill='prepare_grasp'):
    return answer(skill,[350,350,650,650])


def test_old_model_frame_can_propose_but_only_fresh_frame_is_bound():
    old=refresh_frame(age_s=7);new=refresh_frame()
    revised,evidence=refresh_policy().validate(old,new,refresh_answer())
    assert evidence['original_image_age_s']>5 and evidence['fresh_image_age_s']<1
    assert evidence['decision_revision']==old.revision and evidence['refreshed_revision']==new.revision
    assert not evidence['execution_authorized'] and revised['bbox_1000']!=[350,350,650,650]


@pytest.mark.parametrize('change',['empty','ambiguous','moved','camera','serial','joints','tcp','frame','stale','same_revision','too_old'])
def test_proposal_refresh_rejects_missing_changed_or_stale_evidence(change):
    old=refresh_frame(age_s=7);new=refresh_frame(empty=change=='empty',second=change=='ambiguous',
        shift=40 if change=='moved' else 0,camera='d415' if change=='camera' else 'd435',age_s=6 if change=='stale' else 0)
    if change=='ambiguous':
        image=np.full((200,200,3),200,np.uint8);image[70:130,70:130]=[20,20,230]
        image[73:127,73:127]=200;image[78:122,78:122]=[20,20,230]
        ok,jpeg=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,100]);assert ok
        new=replace(new,images={'d435':jpeg.tobytes()})
    if change=='too_old':old=refresh_frame(age_s=60)
    if change=='same_revision':new=replace(new,revision=old.revision)
    if change in ['serial','joints','tcp','frame']:
        state=copy.deepcopy(new.robot_state);fk=copy.deepcopy(new.tcp_fk)
        if change=='serial':state['camera']['d435']['camera_serial']='different'
        if change=='joints':state['joint_state']['position'][0]+=.02
        if change=='tcp':fk['T_base_tcp'][0][3]+=.01
        if change=='frame':fk['frame_id']='different'
        new=replace(new,robot_state=state,tcp_fk=fk)
    with pytest.raises(ValueError):refresh_policy().validate(old,new,refresh_answer())


def test_refresh_does_not_invent_validator_for_unimplemented_object():
    p=refresh_policy();p.config={'perception_profile':'surface_mask','profile_target_ids':['object_1']}
    with pytest.raises(ValueError,match='not_implemented'):p.validate(refresh_frame(age_s=7),refresh_frame(),refresh_answer())


def test_slow_agent_refreshes_then_existing_skill_graph_uses_new_revision(tmp_path,monkeypatch):
    import openarm_agent.visual_task as visual
    import openarm_agent.proposal_refresh as refresh
    real_datetime=datetime
    clock={'stamp':__import__('time').time_ns()}
    class Clock:
        @staticmethod
        def now(tz):return real_datetime.fromtimestamp(clock['stamp']/1e9+.001,tz)
    monkeypatch.setattr(visual,'datetime',Clock);monkeypatch.setattr(refresh,'datetime',Clock)
    bridge=MockGateway(visual_observe=lambda phase,_:refresh_frame('d415' if phase=='global' else 'd435',stamp_ns=clock['stamp']),visual_target='object_1')
    monkeypatch.setattr(bridge,'_now',lambda:Clock.now(timezone.utc))
    class Backend:
        last_call={'model':'synthetic-slow-stub'}
        replies=iter([refresh_answer('move_to_observation_pose'),refresh_answer()])
        def complete(self,prompt,**kw):clock['stamp']+=6_000_000_000;return next(self.replies),6000
    _,_,_,B,cfg,_,mask=fixture()
    preparer=GraspPreparer(cfg,lambda s:{'T_base_camera':B,'source':'synthetic','verified':False},mask_provider=lambda s,t:mask)
    r=run_visual_task('pick',bridge,Backend(),None,tmp_path/'slow',simulate=True,target_id='object_1',grasp_preparer=preparer,proposal_refresher=refresh_policy())
    assert r['outcome']=='grasp_preview',r
    assert len(bridge.visual_actions)==1 and r['hardware_motion_calls']==0
    assert all(c['proposal_refresh']['accepted'] for c in r['cycles'])
    assert bridge.visual_actions[0].expected_revision==r['cycles'][0]['refreshed_observation']['revision']
    assert bridge.visual_actions[0].expected_revision!=r['cycles'][0]['revision']


def test_slow_agent_target_change_cannot_submit_old_proposal(tmp_path,monkeypatch):
    import openarm_agent.visual_task as visual
    import openarm_agent.proposal_refresh as refresh
    real_datetime=datetime;clock={'stamp':__import__('time').time_ns(),'moved':False}
    class Clock:
        @staticmethod
        def now(tz):return real_datetime.fromtimestamp(clock['stamp']/1e9+.001,tz)
    monkeypatch.setattr(visual,'datetime',Clock);monkeypatch.setattr(refresh,'datetime',Clock)
    bridge=MockGateway(visual_observe=lambda phase,_:refresh_frame('d415',stamp_ns=clock['stamp'],shift=40 if clock['moved'] else 0),visual_target='object_1')
    class Backend:
        last_call=None
        def complete(self,prompt,**kw):clock.update(stamp=clock['stamp']+6_000_000_000,moved=True);return refresh_answer('move_to_observation_pose'),6000
    r=run_visual_task('pick',bridge,Backend(),None,tmp_path/'changed',simulate=True,target_id='object_1',max_cycles=1,grasp_preparer=object(),proposal_refresher=refresh_policy())
    assert not bridge.visual_actions and not r['cycles'][0]['proposal_refresh']['accepted']
    assert r['cycles'][0]['proposal_refresh']['reason']=='refresh_target_association_failed'


def test_refresh_ignores_unrelated_red_objects_outside_selected_roi():
    revised,evidence=refresh_policy().validate(refresh_frame(age_s=7,second=True),refresh_frame(second=True),refresh_answer())
    assert evidence['between_frames_box_iou']>.9 and revised['target_id']=='object_1'

@pytest.mark.parametrize('mode,count',[('side',8),('oblique',24),('auto',36)])
def test_approach_families_preserve_contact_and_tool_axes(mode,count):
    p=preview(selection={'grasp_mode':mode})
    assert p['status']=='preview',p
    assert len(p['candidates'])==count
    for c in p['candidates']:
        R=np.asarray(c['rotation_base_tcp'])
        np.testing.assert_allclose(R.T@R,np.eye(3),atol=1e-10)
        assert np.linalg.det(R)==pytest.approx(1.)
        np.testing.assert_allclose(R@[0,0,1],c['approach_axis_base'],atol=1e-10)
        for key,t in c['key_tcp_poses'].items():
            t=np.array(t)
            np.testing.assert_allclose(t[:3,3]+t[:3,:3]@[0,0,.01],c['contact_centers_base_m'][key],atol=1e-10)
        a=np.array(c['approach_axis_base']);grasp=np.array(c['contact_centers_base_m']['grasp']);pre=np.array(c['contact_centers_base_m']['pregrasp'])
        assert (grasp-pre)@a>0
        assert c['path_status']=='not_checked' and not c['execution_authorized']
        assert c['opening_check']=='pass'
    if mode=='auto':assert {x['strategy'] for x in p['candidates']}=={'top_down','side','oblique'}

def test_side_approach_is_horizontal_and_contacts_same_height():
    p=preview(selection={'grasp_mode':'side'})
    for c in p['candidates']:
        assert abs(c['approach_axis_base'][2])<1e-10
        centers=c['contact_centers_base_m']
        assert centers['pregrasp'][2]==pytest.approx(centers['grasp'][2])
        assert c['object_width_m']>=.05-1e-8  # observed extent must not shrink declared size

def test_oblique_without_opening_does_not_pass_jaws():
    p=preview(selection={'grasp_mode':'oblique'},config={'actual_inner_opening_m':None})
    assert p['status']=='preview'
    assert all(c['opening_check']=='unknown' for c in p['candidates'])
    assert 'actual_jaw_opening_not_supported' in p['blockers']

def test_strategy_screening_checks_all_stages_and_stops_on_collision():
    from planning.grasp_frames import screen_grasp_candidates
    rows=preview(selection={'grasp_mode':'side'})['candidates'][:1];calls=[]
    def ik(pose,seed):return {'success':True,'joints':[0.]*7}
    def path(**kw):
        calls.append(kw['phase']);return {'success':True,'collision_free':kw['phase']!='grasp'}
    r=screen_grasp_candidates(rows,solve_ik=ik,check_path=path)[0]
    assert calls==['pregrasp','grasp'] and not r['screening']['passed']
    assert r['screening']['reason']=='grasp_path_not_validated'
    assert not r['execution_authorized']

def test_strategy_screening_cannot_invent_opening_or_execution_permission():
    from planning.grasp_frames import screen_grasp_candidates
    rows=preview(selection={'grasp_mode':'auto'},config={'actual_inner_opening_m':None})['candidates']
    def unexpected(*a,**k):raise AssertionError('must reject before IK')
    r=screen_grasp_candidates(rows,solve_ik=unexpected,check_path=unexpected)
    assert all(x['screening']['reason']=='actual_opening_not_confirmed' for x in r)
    rows=preview(selection={'grasp_mode':'side'})['candidates'][:1]
    r=screen_grasp_candidates(rows,solve_ik=lambda *a,**k:{'success':True,'joints':[0.]*7},check_path=lambda **k:{'success':True,'collision_free':True})
    assert r[0]['screening']['passed'] and not r[0]['execution_authorized']
