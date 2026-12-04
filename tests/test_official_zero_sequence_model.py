"""Run the official right sequence with ideal kinematic stop mocks, no SDK."""
import ast
from enum import IntEnum
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import xml.etree.ElementTree as ET

SOURCE = Path(__file__).resolve().parents[1] / 'generated/official_zero_review_20261103/zero_measurement_candidate.py'


def test_right_sequence_end_pose_is_not_all_model_zero():
    tree = ast.parse(SOURCE.read_text())
    names = {'MECH_LIM_V1', 'J4_FOLD_MARGIN'}
    nodes = [n for n in tree.body if
             isinstance(n, ast.ClassDef) and n.name == 'JointID' or
             isinstance(n, ast.FunctionDef) and n.name in ('j4_fold_delta', '_run_right_sequence') or
             isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets)]
    ns = {'np': np, 'IntEnum': IntEnum, 'time': SimpleNamespace(sleep=lambda _: None)}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    arm, grip = [0.] * 7, [0.]
    J = ns['JointID']
    limits = ns['MECH_LIM_V1']
    def move(_, component, joint, delta, **kwargs):
        component[0 if joint == J.GRIPPER else int(joint)] += delta
    def stop(_, component, joint, step_deg=.2, **kwargs):
        idx = 0 if joint == J.GRIPPER else int(joint)
        before = component[idx]
        component[idx] = limits[joint][1 if step_deg > 0 else 0]
        return component[idx] - before
    ns['interpolate'], ns['bump_to_limit'] = move, stop
    # Only get_motors is needed for the gripper's initial position query.
    class Grip(list):
        def get_motors(self):
            return [SimpleNamespace(get_position=lambda: self[0])]
    gripper = Grip(grip)
    ns['_run_right_sequence'](SimpleNamespace(recv_all=lambda: None), arm, gripper, limits)
    assert np.allclose(np.rad2deg(arm), [0, -90, 0, 0, 0, 0, 0])


def test_j2_reference_ranges_differ_by_exactly_ninety_degrees():
    robot = ET.parse(SOURCE.parents[2] / 'generated/v10_bimanual_stock_gravity.urdf').getroot()
    joint = next(j for j in robot.findall('joint') if j.get('name') == 'openarm_right_joint2')
    model_limits = [float(joint.find('limit').get(k)) for k in ('lower', 'upper')]
    assert np.allclose(np.rad2deg(model_limits), np.array([-100., 100.]) + 90., atol=.001)
