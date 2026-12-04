import copy
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from alignment.supported_cancel import (
    constant_reference_goal, review_supported_start, run_supported_cancel,
)


def data():
    names = [f"openarm_right_joint{i}" for i in range(1, 8)]
    template = dict(actual_rad=[0.]*7, reference_rad=[.004]*7,
        actual_age_sec=0., reference_age_sec=0., dynamic_age_sec=0.,
        dynamic_source_age_sec=0., dynamic={n:dict(mit_kp=60.,mit_kd=2.,
            integral_torque=0.,mit_position_command=.004) for n in names})
    return [dict(copy.deepcopy(template),ros_timestamp=i*.1,host_monotonic=i*.1)
            for i in range(111)]


def forward(q):
    pose = np.eye(4); pose[0,3] = q[0]
    return pose


def check(samples, **kwargs):
    return review_supported_start(samples,forward,reviewed_sample=data()[0],
        topic_publishers=0,action_clients=[],support_confirmed=True,**kwargs)


def test_supported_review_does_not_claim_original_preflight_pass():
    r = check(data())
    assert r["eligible"] and not r["original_stage_a_eligible"]
    assert not r["execution_authorized"]


@pytest.mark.parametrize("change",["reference","posture","gain","integral","missing","short","stale"])
def test_review_is_not_a_general_gap_bypass(change):
    samples = data()
    if change == "reference": samples[-1]["reference_rad"][0] += .001
    if change == "posture": samples[-1]["actual_rad"][0] += .002
    if change == "gain": samples[-1]["dynamic"]["openarm_right_joint4"]["mit_kp"] += 1
    if change == "integral": samples[-1]["dynamic"]["openarm_right_joint4"]["integral_torque"] = .1
    if change == "missing": samples[-1].pop("dynamic")
    if change == "short": samples = samples[:10]
    if change == "stale": samples[-1]["actual_age_sec"] = 1.
    assert not check(samples)["eligible"]


def test_constant_goal_contains_only_reference_no_actual_rebase_or_ik():
    reference = np.arange(7)*.01
    goal = constant_reference_goal([f"j{i}" for i in range(7)], reference)
    assert len(goal.trajectory.points) == 2
    for point in goal.trajectory.points:
        assert list(point.positions) == reference.tolist()
        assert list(point.velocities) == [0.]*7
    assert goal.trajectory.points[0].time_from_start.sec == 0
    assert goal.trajectory.points[0].time_from_start.nanosec == 0
    assert goal.trajectory.points[-1].time_from_start.sec == 4


class Fake:
    def __init__(self, failure=None, terminal="canceled"):
        self.calls,self.failure,self.terminal = [],failure,terminal
    def step(self,name):
        self.calls.append(name)
        if self.failure == name: raise TimeoutError(name+" failed")
    def send_constant(self,**kwargs): self.step("send")
    def observe_active(self,**kwargs): self.step("observe")
    def status(self,**kwargs): self.step("status"); return "active"
    def fresh_actual(self,**kwargs): self.step("actual"); return np.zeros(7)
    def cancel(self,**kwargs): self.step("cancel")
    def wait_terminal(self,**kwargs): self.step("terminal"); return self.terminal
    def verify_hold(self,*args,**kwargs): self.step("verify"); return True
    def operator_fault(self,reason): self.calls.append("alert")


def test_default_denies_all_transport_io():
    fake = Fake()
    assert run_supported_cancel(fake)["outcome"] == "not_authorized"
    assert not fake.calls


def test_success_has_one_send_cancel_and_no_stage_b():
    fake = Fake()
    result = run_supported_cancel(fake,authorized=True)
    assert result["outcome"].startswith("supported_cancel_observed")
    assert fake.calls == ["send","observe","status","actual","cancel","terminal","verify"]


@pytest.mark.parametrize("terminal",["succeeded","aborted","unknown"])
def test_other_terminal_does_not_send_replacement(terminal):
    fake = Fake(terminal=terminal)
    result = run_supported_cancel(fake,authorized=True)
    assert result["outcome"] == "operator_support_required"
    assert "verify" not in fake.calls and fake.calls[-1] == "alert"


@pytest.mark.parametrize("failure",["send","observe","status","actual","cancel","terminal","verify"])
def test_faults_never_retry_or_claim_stopped(failure):
    fake = Fake(failure=failure)
    result = run_supported_cancel(fake,authorized=True)
    assert result["motion_stopped"] is False
    assert fake.calls.count("send") == 1 and fake.calls.count("cancel") <= 1
    assert fake.calls[-1] == "alert"


def test_incomplete_review_cannot_authorize_supported_mode():
    reviewed = data()[0]
    reviewed["dynamic"].pop("openarm_right_joint4")
    result = review_supported_start(data(),forward,reviewed_sample=reviewed,
        topic_publishers=0,action_clients=[],support_confirmed=True)
    assert not result["eligible"]


def test_replay_cli_never_invents_current_ownership(tmp_path):
    root = Path(__file__).resolve().parents[1]
    recording = tmp_path/"trace.json"
    recording.write_text(json.dumps({"samples":data()}))
    output = tmp_path/"report.jsonl"
    result = subprocess.run([sys.executable,str(root/"scripts/stage_a_supported_cancel.py"),
        "--reviewed-state",str(recording),"--replay",str(recording),
        "--output",str(output),"--support-confirmed"],capture_output=True,text=True,
        timeout=10,env=os.environ.copy())
    assert result.returncode == 2, result.stderr
    report = json.loads(output.read_text())
    assert report["motion_sent"] is False
    assert not report["review"]["eligible"]
    assert "unverified_in_offline_replay" in report["review"]["other_action_clients"]


def test_replay_execution_combination_rejected_before_output_or_ros(tmp_path):
    root = Path(__file__).resolve().parents[1]
    output = tmp_path/"report.jsonl"
    result = subprocess.run([sys.executable,str(root/"scripts/stage_a_supported_cancel.py"),
        "--reviewed-state",str(tmp_path/"nonexistent.json"),
        "--replay",str(tmp_path/"nonexistent.json"),"--output",str(output),
        "--support-confirmed","--execute-supported-cancel"],
        capture_output=True,text=True,timeout=10,env=os.environ.copy())
    assert result.returncode == 2 and "not replay" in result.stderr
    assert not output.exists()


def test_control_thread_review_gap_is_rejected_not_excused_as_fk_work():
    samples = data()
    final = copy.deepcopy(samples[-1])
    final["ros_timestamp"] += .4925675392150879
    final["host_monotonic"] += .5849854499974754
    result = check([*samples,final])
    assert not result["eligible"]
    assert "feedback timestamp discontinuity" in result["reasons"]


def test_twenty_hz_baseline_preserves_quietness_and_timestamp_rules():
    samples = data()
    for i,sample in enumerate(samples):
        sample["ros_timestamp"] = i*.05
        sample["host_monotonic"] = i*.05
    # Extend duration rather than relaxing the ten-second observation rule.
    extended = []
    for i in range(221):
        row = copy.deepcopy(samples[0])
        row["ros_timestamp"] = row["host_monotonic"] = i*.05
        extended.append(row)
    assert check(extended)["eligible"]
