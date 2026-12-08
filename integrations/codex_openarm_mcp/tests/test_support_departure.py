"""Pure offline support review; no live exception is installed by these tests."""
import importlib.util
from pathlib import Path
import pytest
p=Path(__file__).resolve().parents[1]/'execution_worker/support_departure.py'
s=importlib.util.spec_from_file_location('support_departure_test',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)


def test_initial_model_overlap_can_only_depart():
 assert m.review_clearances([-.006,-.006,-.002,.001,.1])['clears_support']


@pytest.mark.parametrize('values',[[-.006,-.007,.1],[-.006,-.001],[-.006,.001,0,.1],[0,float('nan'),1]])
def test_deepening_nonclearance_reentry_missing_rejected(values):
 with pytest.raises(ValueError):m.review_clearances(values)


def test_only_exact_object_table_pair_eligible():
 assert m.contacts_eligible([['current_target_red_cube','front_table']])
 for pairs in ([],[['front_table','openarm_right_right_finger']], [['front_table','current_target_red_cube'],['current_target_red_cube','right_d435_bracket_envelope']]):
  assert not m.contacts_eligible(pairs)


def test_actual_lift_roundoff_is_numerically_same_initial_contact():
 initial=-0.006381126306833874
 repeated=-0.006381126306833932
 assert not m.numerically_below(repeated,initial)
 assert m.review_clearances([initial,repeated,.09966081311999422])['clears_support']


def test_real_additional_penetration_remains_rejected():
 initial=-0.006381126306833874
 assert m.numerically_below(initial-1e-8,initial)
 with pytest.raises(ValueError,match='support_penetration_increases'):
  m.review_clearances([initial,initial-1e-8,.1])
