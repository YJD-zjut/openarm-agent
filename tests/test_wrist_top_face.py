import cv2
import numpy as np
import pytest

from perception.wrist_top_face import detect_red_top_face_candidate


def test_detects_projected_red_quad_center_and_reports_frame_contact():
    image = np.full((240, 320, 3), 220, dtype=np.uint8)
    quad = np.array([[80, 0], [240, 20], [220, 180], [70, 170]], np.int32)
    cv2.fillConvexPoly(image, quad, (20, 20, 230))

    result = detect_red_top_face_candidate(image)

    np.testing.assert_allclose(result.center_px, [154.34, 95.58], atol=0.1)
    assert result.mask_touches_frame
    assert result.red_fraction > 0.95
    assert abs(result.edge_angle_deg) < 20.0


def test_rejects_image_without_large_red_quadrilateral():
    image = np.full((120, 160, 3), 220, dtype=np.uint8)
    with pytest.raises(ValueError, match="no sufficiently large red quadrilateral"):
        detect_red_top_face_candidate(image)
