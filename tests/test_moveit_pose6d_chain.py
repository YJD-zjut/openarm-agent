import json
from pathlib import Path
import numpy as np
import pytest
from execution.moveit_pose6d import run_chain, pose_matrix

class Hooks:
    def __init__(self, fail=None): self.calls=[];self.fail=fail;self.goal=None
    def step(self,name,value=None):
        self.calls.append(name)
        if self.fail==name: raise RuntimeError(name+'_failed')
        return value
    def preflight(self):return self.step('preflight')
    def moveit(self):return self.step('moveit',{'success':True,'moveit_error_code':1})
    def feedback(self):return self.step('feedback')
    def handoff(self):return self.step('handoff')
    def prepare(self,goal):self.goal=goal;return self.step('prepare',{'goal_tcp_matrix':goal.tolist()})
    def correct(self):return self.step('correct',{'completed':True,'guard_fault':None})
    def observe(self):return self.step('observe',{'fresh_after_correction':True,'revision':'new'})
    def assess(self,goal,observation):
        assert np.array_equal(goal,self.goal)
        return self.step('assess',{'arrived':True,'position_error_mm':1.5})

def test_automatic_full_chain_same_goal(tmp_path):
    h=Hooks();r=run_chain(h,np.eye(4),tmp_path/'run','r1')
    assert r['success'] and r['next_skill']=='observe_local'
    assert h.calls==['preflight','moveit','feedback','handoff','prepare','correct','observe','assess']
    assert r['gripper_commands']==0

@pytest.mark.parametrize('failure',['preflight','moveit','feedback','handoff','prepare','correct','observe','assess'])
def test_failure_stops_no_retry(tmp_path,failure):
    h=Hooks(failure);r=run_chain(h,np.eye(4),tmp_path/'run',failure)
    assert not r['success'] and r['next_skill']=='stop'
    assert h.calls[-1]==failure and h.calls.count(failure)==1
    assert json.load(open(tmp_path/'run/result.json'))['error']==failure+'_failed'

def test_moveit_success_is_not_arrival(tmp_path):
    h=Hooks();h.moveit=lambda:{'success':False,'moveit_error_code':-4}
    r=run_chain(h,np.eye(4),tmp_path/'run','badmove')
    assert not r['success'] and 'handoff' not in h.calls

def test_changed_correction_goal_rejected(tmp_path):
    h=Hooks();bad=np.eye(4);bad[0,3]=.01
    h.prepare=lambda g:{'goal_tcp_matrix':bad.tolist()}
    r=run_chain(h,np.eye(4),tmp_path/'run','changed')
    assert r['error']=='correction_goal_changed' and 'correct' not in h.calls

@pytest.mark.parametrize('value',[{'completed':False,'guard_fault':None},{'completed':True,'guard_fault':'fault'}])
def test_guard_or_incomplete_stops_observation(tmp_path,value):
    h=Hooks();h.correct=lambda:value
    r=run_chain(h,np.eye(4),tmp_path/'run','badguard')
    assert not r['success'] and 'observe' not in h.calls

def test_stale_image_rejected(tmp_path):
    h=Hooks();h.observe=lambda:{'fresh_after_correction':False}
    r=run_chain(h,np.eye(4),tmp_path/'run','stale')
    assert not r['success'] and 'assess' not in h.calls

def test_remaining_error_rejected(tmp_path):
    h=Hooks();h.assess=lambda *a:{'arrived':False}
    r=run_chain(h,np.eye(4),tmp_path/'run','error')
    assert r['error']=='actual_goal_not_reached'

def test_duplicate_id_different_output_rejected(tmp_path):
    run_chain(Hooks(),np.eye(4),tmp_path/'first','same')
    h=Hooks()
    with pytest.raises(FileExistsError):run_chain(h,np.eye(4),tmp_path/'second','same')
    assert not h.calls

def test_collision_before_execution(tmp_path):
    (tmp_path/'collision_incident.json').write_text('{}');h=Hooks()
    with pytest.raises(RuntimeError,match='collision_latched'):run_chain(h,np.eye(4),tmp_path/'run','collision')
    assert not h.calls

def test_collision_after_trajectory_blocks_handoff(tmp_path):
    h=Hooks()
    def collided():
        (tmp_path/'collision_incident.json').write_text('{}')
        return {'success':True,'moveit_error_code':1}
    h.moveit=collided;r=run_chain(h,np.eye(4),tmp_path/'run','latecollision')
    assert not r['success'] and 'handoff' not in h.calls

@pytest.mark.parametrize('bad',[np.zeros((4,4)),np.full((4,4),np.nan),np.eye(3)])
def test_bad_goal_rejected(bad):
    with pytest.raises(ValueError):pose_matrix(bad)


def test_prepare_failure_preserves_partial_motion_and_handoff(tmp_path):
    h=Hooks('prepare')
    h.feedback=lambda:{'joint_state':{'position':[.1]*7},'image':{'data_base64':'do_not_duplicate'}}
    h.handoff=lambda:{'switch_ok':True,'retained_reference_rad':[.2]*7}
    r=run_chain(h,np.eye(4),tmp_path/'run','partial')
    assert not r['success'] and r['partial_motion_possible']
    assert r['moveit_execution']['success']
    assert r['retained_reference_handoff']['retained_reference_rad']==[.2]*7
    assert 'pose6d_started' not in r
    assert 'image' not in r['post_moveit_feedback']
    assert r['active_stage']=='prepare_pose6d'


def test_specific_controller_failure_reaches_original_receipt(tmp_path):
    out=tmp_path/'run';out.mkdir()
    detail={'failure_type':'feedback_stale','error':'Feedback older than 100ms','feedback_age_s':.12}
    (out/'controller_failure.json').write_text(json.dumps(detail))
    r=run_chain(Hooks('correct'),np.eye(4),out,'feedback')
    assert r['failure_type']=='feedback_stale' and r['controller_failure']==detail
    assert 'moveit' in r['completed_execution_stages'] and r['remaining_execution_stage']=='pose6d'
    assert not r['success']
