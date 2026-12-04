import importlib.util
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('wrist_payload', ROOT / 'scripts/prepare_wrist_payload_gravity_urdf.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_payload_changes_only_right_inertial_and_preserves_source():
    root = ET.parse(ROOT / 'generated/v10_bimanual_stock_gravity.urdf').getroot()
    before = ET.tostring(root)
    updated, summary = module.add_right_payload(root, .12, [.1, 0, -.02])
    assert ET.tostring(root) == before
    assert summary['combined_mass_kg'] == pytest.approx(.542050906866)
    for old, new in zip(root, updated):
        if old.tag == 'link' and old.get('name') == 'openarm_right_hand':
            old.remove(old.find('inertial'))
            new.remove(new.find('inertial'))
        assert ET.tostring(old) == ET.tostring(new)


@pytest.mark.parametrize('mass,center', [(-.1, [0, 0, 0]), (.8, [0, 0, 0]),
                                       (.12, [.4, 0, 0]), (.12, [float('nan'), 0, 0])])
def test_invalid_payload_is_rejected(mass, center):
    root = ET.parse(ROOT / 'generated/v10_bimanual_stock_gravity.urdf').getroot()
    with pytest.raises(ValueError):
        module.add_right_payload(root, mass, center)


def test_mass_first_moment_and_positive_inertia():
    root = ET.parse(ROOT / 'generated/v10_bimanual_stock_gravity.urdf').getroot()
    old = root.find("./link[@name='openarm_right_hand']/inertial")
    old_mass = float(old.find('mass').get('value'))
    old_center = np.fromstring(old.find('origin').get('xyz'), sep=' ')
    updated, summary = module.add_right_payload(root, .12, [.1, 0, -.02])
    assert np.allclose(summary['combined_mass_kg'] * np.array(summary['combined_center_in_hand_m']),
                       old_mass * old_center + .12 * np.array([.1, 0, -.02]))
    i = updated.find("./link[@name='openarm_right_hand']/inertial/inertia")
    tensor = np.array([[float(i.get('ixx')), float(i.get('ixy')), float(i.get('ixz'))],
                       [float(i.get('ixy')), float(i.get('iyy')), float(i.get('iyz'))],
                       [float(i.get('ixz')), float(i.get('iyz')), float(i.get('izz'))]])
    assert np.linalg.eigvalsh(tensor).min() > 0
