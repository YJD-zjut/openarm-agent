from alignment.local_visual_servo import pixel_error_to_tcp_delta


def test_pixel_mapping_is_bounded():
    delta = pixel_error_to_tcp_delta([100.0, 0.0], [[1e-4, 0.0], [0.0, 1e-4]])
    assert abs(delta[0]) <= 0.0008


def test_pixel_mapping_respects_total_offset():
    delta = pixel_error_to_tcp_delta(
        [100.0, 0.0], [[1e-4, 0.0], [0.0, 1e-4]], [0.0038, 0.0]
    )
    assert 0.0 <= 0.0038 + delta[0] <= 0.004
