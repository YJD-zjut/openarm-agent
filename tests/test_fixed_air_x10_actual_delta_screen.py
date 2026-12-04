import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]


def test_actual_delta_screen_preserves_reference_origin_without_rebase():
    plan = json.loads((ROOT / "logs/fixed_air_x10_actual_delta_screen_20261102_01.json").read_text())
    actual = np.asarray(plan["right"]["actual_rad"])
    reference = np.asarray(plan["right"]["command_rad"])
    waypoints = np.asarray(plan["waypoints_rad"])
    assert plan["path_semantics"] == "actual_ik_delta_plus_retained_reference"
    assert plan["execution_allowed"] is False
    assert plan["model_checks"] == 22 and not plan["model_invalid"]
    assert np.array_equal(waypoints[0], reference)
    assert np.max(np.abs(np.diff(waypoints, axis=0))) <= .012
    assert np.max(np.abs(reference - actual)) > .01  # Rebase is not a no-op here.
    assert np.allclose(plan["actual_offset_model_delta_mm"], [10, 0, 0], atol=.01)
    assert np.allclose(plan["reference_model_delta_mm"], [10.109, -.279, .050], atol=.01)
