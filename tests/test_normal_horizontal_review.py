import ast
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def test_review_cannot_claim_execution_or_historical_validation():
    p = json.loads((ROOT / 'logs/normal_horizontal_review_20261027.json').read_text())
    assert not p['execution_allowed']
    assert not p['historically_executed_horizontal_path']
    assert not p['physical_trajectory_verified']
    assert p['source_is_saved_state_not_fresh_preflight']


def test_geometry_review_keeps_original_increment_bound():
    p = json.loads((ROOT / 'logs/normal_horizontal_review_20261027.json').read_text())
    q = np.array(p['waypoints_rad'])
    assert q.shape == (31, 7)
    assert np.max(abs(np.diff(q, axis=0))) <= .012
    assert np.allclose(p['command_delta_mm'], [30, 0, 0], atol=.001)
    assert p['command_orientation_error_deg'] < .15
    assert p['model_checks'] == 1320 and p['model_collision_free']
    assert p['gravity_no_clipping_predicted']


def test_existing_small_test_runner_still_rejects_30mm():
    tree = ast.parse((ROOT / 'scripts/measure_stage3_x_response_once.py').read_text())
    arguments = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and n.args
                 and isinstance(n.args[0], ast.Constant) and n.args[0].value == '--distance-mm']
    assert len(arguments) == 1
    choices = next(k.value for k in arguments[0].keywords if k.arg == 'choices')
    assert ast.literal_eval(choices) == (2, 10)
