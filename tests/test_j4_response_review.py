import copy
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("j4_review", ROOT / "scripts/plan_j4_response_review.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.fixture
def reviewed():
    rows = [json.loads(line) for line in
        (ROOT / "logs/20261022_task_motion_x_plus2_03.jsonl").read_text().splitlines()]
    state = [r for r in rows if r["event"] == "post_cancel"][-1]
    kin = module.SerialChainKinematics.from_urdf_file(
        ROOT / "generated/v10_bimanual_stock_d435_gravity_candidate.urdf", "right")
    return state, kin


def test_only_j4_reference_changes_without_support_reset(reviewed):
    state, kin = reviewed
    saved = copy.deepcopy(state)
    result = module.review(state, kin)
    assert state == saved
    delta = np.array(result["target_rad"])-state["reference"]
    assert delta == pytest.approx([0, 0, 0, .006, 0, 0, 0])
    assert result["points"][0] == dict(seconds=0., positions=state["reference"])
    assert result["position_pd_change_if_motionless_nm"][3] == pytest.approx(.36)
    assert result["model_max_translation_m"] < .006
    assert result["model_max_rotation_deg"] < 1
    assert not result["execution_authorized"]
    assert not result["dynamic_support_and_collision_verified"]
    assert not result["intentionally_fixed_orientation"]


def test_large_support_gap_is_not_reset_or_hidden(reviewed):
    state, kin = reviewed
    state["reference"][0] += .002
    with pytest.raises(ValueError, match="gap"):
        module.review(state, kin)


def test_nonfinite_support_cannot_be_accepted(reviewed):
    state, kin = reviewed
    state["dynamic"]["openarm_right_joint4"]["integral_torque"] = float("nan")
    with pytest.raises(ValueError, match="telemetry"):
        module.review(state, kin)


def test_joint_isolation_guard(reviewed):
    state, kin = reviewed
    plan = module.review(state, kin)
    module.check_isolation(plan, state["q"])
    q = np.array(state["q"])
    q[6] += .0011
    with pytest.raises(RuntimeError, match="Non-J4"):
        module.check_isolation(plan, q)
    q = np.array(state["q"])
    q[3] += .0091
    with pytest.raises(RuntimeError, match="J4 actual"):
        module.check_isolation(plan, q)


@pytest.mark.parametrize("increment", [-.006, .006])
def test_both_directions_preserve_support_and_use_signed_guard(reviewed, increment):
    state, kin = reviewed
    plan = module.review(state, kin, increment)
    delta = np.array(plan["target_rad"])-state["reference"]
    assert delta == pytest.approx([0, 0, 0, increment, 0, 0, 0])
    assert plan["retained_integral_nm"][3] == state["dynamic"]["openarm_right_joint4"]["integral_torque"]
    correct = np.array(state["q"])
    correct[3] += np.sign(increment)*.002
    assert not module.motion_opposes_command(plan, correct)
    wrong = np.array(state["q"])
    wrong[3] -= np.sign(increment)*.002
    assert module.motion_opposes_command(plan, wrong)
    assert not plan["execution_authorized"]


@pytest.mark.parametrize("increment", [0., -.012, .012, float("nan")])
def test_unreviewed_amplitude_is_rejected(reviewed, increment):
    state, kin = reviewed
    with pytest.raises(ValueError, match="signed"):
        module.review(state, kin, increment)
