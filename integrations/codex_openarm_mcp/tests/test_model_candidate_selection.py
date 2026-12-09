"""No ROS or robot: selecting model-named directions must not pick list[0]."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import pytest


def planner():
 p=Path(__file__).resolve().parents[1]/'experiments/stage4_prepare_opening_bundle.py'
 s=importlib.util.spec_from_file_location('candidate_selection_experiment',p)
 m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m


def test_exact_model_direction_is_selected_even_when_not_first():
 m=planner();surface={'source':'free'}
 first={'strategy':'top_down','yaw_variant_deg':0,'approach_tilt_deg':0.}
 wanted={'strategy':'top_down','yaw_variant_deg':90,'approach_tilt_deg':0.}
 geometry=SimpleNamespace(make_candidates=lambda *args:([first,wanted],{}))
 selection={'preferred':{**wanted,'pose_estimate_kind':'raw','candidate_id':'old-preview:1'},'backup':None}
 rows=m.selected_candidates(geometry,{'geometry_evidence':{'surface':surface}}, {},None,selection)
 assert rows==[('preferred','raw',surface,wanted)]


def test_unavailable_direction_does_not_fall_back_to_first_candidate():
 m=planner();geometry=SimpleNamespace(make_candidates=lambda *args:([{'strategy':'side','approach_tilt_deg':90.,'approach_azimuth_deg':0.,'tool_roll_deg':0.}],{}))
 selection={'preferred':{'strategy':'side','pose_estimate_kind':'raw','approach_tilt_deg':90.,'approach_azimuth_deg':90.,'tool_roll_deg':180.}}
 with pytest.raises(ValueError,match='not_uniquely_recovered'):
  m.selected_candidates(geometry,{'geometry_evidence':{'surface':{}}},{},None,selection)


def test_rejected_support_estimate_cannot_be_selected():
 m=planner();selection={'preferred':{'pose_estimate_kind':'support_constrained'}}
 with pytest.raises(ValueError,match='unavailable'):
  m.selected_candidates(None,{'support_comparison':{'accepted':False}}, {},None,selection)


def test_ordered_model_alternatives_keep_exact_direction_and_order():
 m=planner();a={'strategy':'top_down','yaw_variant_deg':0,'approach_tilt_deg':0.};b={**a,'yaw_variant_deg':90}
 geometry=SimpleNamespace(make_candidates=lambda *args:([a,b],{}))
 selection={'requested':[{**b,'pose_estimate_kind':'raw'},{**a,'pose_estimate_kind':'raw'}]}
 rows=m.selected_candidates(geometry,{'geometry_evidence':{'surface':{}}},{},None,selection)
 assert [r[3]['yaw_variant_deg'] for r in rows]==[90,0]
 assert [r[0] for r in rows]==['requested_0','requested_1']


@pytest.mark.parametrize('accepted',[True,False])
def test_support_is_separate_carry_geometry_and_does_not_retarget_grasp(accepted):
 m=planner();surface={'source':'free'};support={'source':'observed_support'}
 wanted={'strategy':'top_down','yaw_variant_deg':90,'approach_tilt_deg':0.,
         'key_tcp_poses':{'grasp':'original_grasp','pregrasp':'original_pregrasp'}}
 geometry=SimpleNamespace(make_candidates=lambda *args:([wanted],{}))
 preview={'revision':'current-camera-frame','geometry_evidence':{'surface':surface},
          'support_comparison':{'accepted':accepted,'support_surface':support}}
 result=m.selected_candidates(geometry,preview,{},None,{'preferred':{**wanted,'pose_estimate_kind':'raw'}})[0][3]
 assert result['key_tcp_poses']==wanted['key_tcp_poses']
 assert 'carry_support_geometry' not in wanted
 if accepted:
  assert result['carry_support_geometry']['surface']==support
  assert result['carry_support_geometry']['revision']==preview['revision']
 else:assert 'carry_support_geometry' not in result
