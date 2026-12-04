import numpy as np

from scripts.add_measured_table_scene import box_from_plane


def test_box_top_follows_measured_plane_with_margin():
    plane = {"normal": [-.0426, .0826, .9957], "offset_d": -.2855}
    box = box_from_plane(plane, length=.75, width=.9, height=.31,
                         front_x=.08, center_y=0., margin=.005)
    center = np.asarray(box["center_xyz"])
    rotation = np.asarray(box["rotation"])
    normal = np.asarray(box["plane_normal"])
    assert np.linalg.det(rotation) > .999
    np.testing.assert_allclose(
        np.dot(normal, center + rotation[:, 2] * .155) + box["plane_offset_d"], .005, atol=1e-9)
    for x in (-.375, .375):
        for y in (-.45, .45):
            point = center + rotation @ [x, y, .155]
            np.testing.assert_allclose(np.dot(normal, point) + box["plane_offset_d"], .005, atol=1e-9)
