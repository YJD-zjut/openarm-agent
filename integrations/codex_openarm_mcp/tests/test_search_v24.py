import sys,time
from pathlib import Path
import pytest
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'execution_worker')]
from candidate_search import search_levels,duplicate_of
from openarm_mcp.candidate_scope import select

def candidate(i,face,angle=30):
    return dict(candidate_id=str(i),strategy='oblique',pose_estimate_kind='raw',
                approach_tilt_deg=angle,approach_azimuth_deg=90,tool_roll_deg=180,
                rotation_change_rad=i,
                face_alignment={'selected_face_pair_axis':face,'closing_axis_base':[1,0,0]})

def test_task_covers_other_face_and_explicit_never_expands():
    rows=[candidate(0,'minor'),candidate(1,'minor',45),candidate(2,'major')]
    assert len(select({'candidates':rows},['0'],'selected',{}))==1
    assert len(select({'candidates':rows},['0'],'task',{}))==3
    first,second=search_levels(rows)
    assert first==[0,2] and second==[1]

def test_task_forbidden_face_never_enters_search():
    rows=[candidate(0,'minor'),candidate(1,'major')]
    assert [r['candidate_id'] for r in select({'candidates':rows},['0'],'task',{'face_pairs':['minor']})]==['0']
    with pytest.raises(ValueError,match='conflicts'):
        select({'candidates':rows},['1'],'task',{'face_pairs':['minor']})

def test_failed_ids_excluded_but_remaining_face_kept():
    rows=[candidate(0,'minor'),candidate(1,'major')]
    assert [r['candidate_id'] for r in select({'candidates':rows},['0'],'task',{},['0'])]==['1']

def test_actual_solver_deadline_interrupts_inside_solve():
    import numpy as np
    from types import SimpleNamespace
    from planning.compensation_aware_reference import bounded_reference
    model=SimpleNamespace(lower_bounds=np.full(7,-2.),upper_bounds=np.full(7,2.),
                          within_limits=lambda q:True,forward=lambda q:np.eye(4))
    with pytest.raises(TimeoutError,match='search_budget'):
        bounded_reference(model,np.zeros(7),np.zeros(7),np.eye(4),deadline=time.monotonic()-1)

def test_budget_interrupt_not_consumed_as_infeasible():
    from task_preparation import candidate_recovery
    c=candidate(0,'major')
    r=candidate_recovery({'candidates':[c]},[c],{'search':{'budget_exhausted':True},'candidates':[{'candidate_id':'0','result':{'error':'search_budget_exhausted'}}]})
    assert r['budget_exhausted'] and not r['search_exhausted'] and r['unsubmitted_count']==1


def test_task_scope_needs_no_fixed_candidate():
    rows=[candidate(0,'minor'),candidate(1,'major')]
    assert select({'candidates':rows},[],'task',{})==rows

def test_supplement_rebuilds_contact_fields_without_granting_execution():
    import numpy as np
    from types import SimpleNamespace
    from constraint_supplement import generate
    rotation=np.diag([1.,-1.,-1.])
    def forward(q):
        t=np.eye(4);t[:3,:3]=rotation;t[:3,3]=q[:3];return t
    model=SimpleNamespace(lower_bounds=np.full(7,-2.),upper_bounds=np.full(7,2.),forward=forward)
    surface={'normal_base':[0,0,1],'major_axis_base':[1,0,0],
             'top_center_base_m':[0,0,.05],'length_m':.05,'width_m':.05,
             'footprint_base_m':[[-.025,-.025,.05],[.025,-.025,.05],[.025,.025,.05],[-.025,.025,.05]]}
    cfg={'contact_center':{'translation_tcp_m':[0,0,.01342],'source':'urdf_derived'},
         'closing_axis_tcp':[0,1,0],'approach_axis_tcp':[0,0,1],'object_height_m':.05,
         'pregrasp_clearance_above_top_m':.055,'lift_distance_m':.105}
    original={'key_tcp_poses':{'grasp':forward(np.zeros(7)).tolist()},'strategy':'oblique','execution_authorized':False}
    row=next(generate([('original','raw',surface,original)],model,np.zeros(7),np.zeros(7),cfg,time.monotonic()+5))
    c=row[3];t=np.array(c['key_tcp_poses']['grasp'])
    np.testing.assert_allclose(t[:3,3]+t[:3,:3]@np.array([0,0,.01342]),c['contact_centers_base_m']['grasp'])
    np.testing.assert_allclose(t[:3,:3]@np.array([0,1,0]),[0,-1,0])
    assert c['pregrasp_distance_m']>=.055
    assert c['execution_authorized'] is False

def test_task_tilt_intent_filters_even_otherwise_allowed_face():
    rows=[candidate(0,'major',30),candidate(1,'major',60)]
    assert select({'candidates':rows},[],'task',{'maximum_tilt_deg':45})==rows[:1]
