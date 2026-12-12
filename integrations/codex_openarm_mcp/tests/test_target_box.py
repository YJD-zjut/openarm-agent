import pytest
from scene.target_box import box_from_top, commissioned_cube

SURFACE = dict(top_center_base_m=[.3,.1,.2], normal_base=[0,0,1], major_axis_base=[1,0,0])


def test_distinct_profiles():
    old = commissioned_cube(SURFACE)
    assert old['id'] == 'current_target_red_cube'
    assert old['pose']['position']['z'] == pytest.approx(.175)
    new = box_from_top(SURFACE,[.09,.03,.02],object_id='shadow_a',frame='openarm_body_link0')
    assert new['pose']['position']['z'] == pytest.approx(.19)
    assert new['primitives'][0]['dimensions'] == [.09,.03,.02]


@pytest.mark.parametrize('dims', [[1,1], [1,0,1], [1,float('nan'),1], [1,-1,1]])
def test_bad_dimensions(dims):
    with pytest.raises(ValueError):
        box_from_top(SURFACE,dims,object_id='shadow_a',frame='base')
