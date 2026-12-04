import copy
import json
from pathlib import Path

import numpy as np

from alignment.stage_a_preflight import review
from controllers.serial_chain_kinematics import SerialChainKinematics

ROOT = Path(__file__).resolve().parents[1]


def samples():
    return [dict(actual_rad=[0.]*7,reference_rad=[0.]*7,
                 ros_timestamp=i*.1,host_monotonic=i*.1,
                 actual_age_sec=0.,reference_age_sec=0.,dynamic_age_sec=0.,
                 dynamic_source_age_sec=0.) for i in range(111)]


def fk(q):
    t = np.eye(4)
    t[0,3] = q[0]
    return t


def test_current_recording_blocks_stage_a():
    data = json.loads((ROOT / "logs/20261020_stageA_readonly_precheck_01.json").read_text())
    kin = SerialChainKinematics.from_urdf_file(ROOT / "generated/v10_bimanual_stock_gravity.urdf","right")
    result = review(data["samples"],kin.forward,topic_publishers=0,
                    action_clients=["/moveit_simple_controller_manager"])
    assert not result["eligible"] and not result["execution_authorized"]
    assert any("joint drift" in r for r in result["reasons"])


def test_quiet_data_never_authorize_execution():
    result = review(samples(),fk,topic_publishers=0,action_clients=[])
    assert result["eligible"] and not result["execution_authorized"]


def test_missing_compensation_and_other_client_block():
    data = samples()
    del data[0]["dynamic_age_sec"]
    result = review(data,fk,topic_publishers=0,action_clients=["other"])
    assert not result["eligible"]
    assert len(result["reasons"]) == 2


def test_reference_change_or_large_gap_blocks():
    data = samples()
    data[-1]["reference_rad"][0] = .002
    result = review(data,fk,topic_publishers=0,action_clients=[])
    assert any("reference changed" in r for r in result["reasons"])
    assert any("gap" in r for r in result["reasons"])


def test_duplicate_timestamp_blocks():
    data = samples()
    data[1] = copy.deepcopy(data[0])
    assert not review(data,fk,topic_publishers=0,action_clients=[])["eligible"]


def test_exact_fk_reuse_preserves_single_sample_tcp_excursion():
    data = samples()
    data[50]["actual_rad"][0] = .0004
    calls = []
    def counted(q):
        calls.append(tuple(q))
        return fk(q)
    result = review(data,counted,topic_publishers=0,action_clients=[])
    assert len(calls) == 2
    assert "model TCP drift exceeds stage-A quietness bound" in result["reasons"]


def test_exact_fk_reuse_does_not_reduce_timestamp_checks():
    data = samples()
    data[50]["ros_timestamp"] = data[49]["ros_timestamp"]
    calls = []
    def counted(q):
        calls.append(tuple(q))
        return fk(q)
    result = review(data,counted,topic_publishers=0,action_clients=[])
    assert len(calls) == 1
    assert "feedback timestamp discontinuity" in result["reasons"]
