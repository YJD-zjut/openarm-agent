import cv2
import numpy as np
import pytest

from perception.reference_face_detector import detect_reference_face, face_center, validate_edge_evidence, supplement_weak_edges


def test_three_good_edges_cannot_hide_missing_fourth():
    values = np.zeros((4, 60))
    values[3] = 8.
    assert values.mean() < 3.
    with pytest.raises(ValueError, match="Unsupported face edge"):
        validate_edge_evidence(values)


def test_fragmented_edge_rejected_despite_low_average():
    values = np.zeros((4, 60))
    values[3, :20] = 4.
    assert values.mean() < 1.
    with pytest.raises(ValueError, match="Unsupported face edge"):
        validate_edge_evidence(values)


def test_all_four_edges_supported():
    distances, supports = validate_edge_evidence(np.ones((4, 60)))
    assert distances == (1., 1., 1., 1.)
    assert supports == (1., 1., 1., 1.)


def test_nonfinite_evidence_rejected():
    with pytest.raises(ValueError, match="Invalid edge evidence"):
        validate_edge_evidence(np.full((4, 60), np.nan))


def test_center_is_diagonal_intersection():
    quad = np.array([[80, 0], [240, 20], [220, 180], [70, 170]], np.float32)
    np.testing.assert_allclose(face_center(quad), [154.34, 95.58], atol=.1)


def test_rejects_crossed_annotation():
    with pytest.raises(ValueError):
        face_center([[10, 10], [110, 110], [110, 10], [10, 110]])


def test_rejects_missing_red():
    with pytest.raises(ValueError, match="Insufficient red"):
        detect_reference_face(np.full((200, 240, 3), 200, np.uint8),
                              [[20, 20], [100, 20], [100, 100], [20, 100]])


@pytest.mark.parametrize("mode", ["gray", "color", "gray_then_color", "per_edge"])
def test_finds_translated_face_without_using_target_label(mode):
    image = np.full((240, 320, 3), 210, np.uint8)
    reference = np.array([[40, 30], [140, 30], [130, 130], [35, 130]], np.float32)
    actual = reference + [70, 45]
    cv2.fillConvexPoly(image, actual.astype(np.int32), (35, 35, 180))
    detected = detect_reference_face(image, reference, scales=[1.], edge_mode=mode)
    np.testing.assert_allclose(detected.center_px, face_center(actual), atol=2.)
    assert detected.edge_mode_used == ("gray" if mode == "gray_then_color" else mode)


def test_color_repair_freezes_three_reliable_lines():
    p = np.array([[40, 40], [140, 40], [140, 140], [40, 140]], np.float32)
    gray = np.zeros((200, 200), np.uint8)
    for a, b in [((140, 30), (140, 150)), ((30, 140), (150, 140)), ((40, 30), (40, 150))]:
        cv2.line(gray, a, b, 255, 1)
    color = gray.copy()
    cv2.line(color, (30, 35), (150, 35), 255, 1)
    gd = np.minimum(cv2.distanceTransform(255-gray, cv2.DIST_L2, 3), 12)
    cd = np.minimum(cv2.distanceTransform(255-color, cv2.DIST_L2, 3), 12)
    result, reliable, _ = supplement_weak_edges(p, gd, cd)
    assert reliable == (False, True, True, True)
    np.testing.assert_allclose(result[:2, 1], 35, atol=1)
    np.testing.assert_allclose(result[[1, 2], 0], 140, atol=1e-4)
    np.testing.assert_allclose(result[[2, 3], 1], 140, atol=1e-4)
    np.testing.assert_allclose(result[[3, 0], 0], 40, atol=1e-4)


def test_no_repair_without_reliable_gray_edges():
    p = np.array([[40, 40], [140, 40], [140, 140], [40, 140]], np.float32)
    with pytest.raises(ValueError, match="Insufficient reliable"):
        supplement_weak_edges(p, np.full((200, 200), 12, np.float32), np.zeros((200, 200), np.float32))


def test_missing_color_edge_is_rejected():
    p = np.array([[40, 40], [140, 40], [140, 140], [40, 140]], np.float32)
    edge = np.zeros((200, 200), np.uint8)
    cv2.line(edge, (40, 40), (40, 140), 255)
    cv2.line(edge, (40, 140), (140, 140), 255)
    cv2.line(edge, (140, 140), (140, 40), 255)
    gd = np.minimum(cv2.distanceTransform(255-edge, cv2.DIST_L2, 3), 12)
    with pytest.raises(ValueError, match="No supported color"):
        supplement_weak_edges(p, gd, np.full((200, 200), 12, np.float32))


def test_two_uncertain_edges_rejected():
    p = np.array([[40, 40], [140, 40], [140, 140], [40, 140]], np.float32)
    edge = np.zeros((200, 200), np.uint8)
    cv2.line(edge, (140, 40), (140, 140), 255)
    cv2.line(edge, (40, 140), (140, 140), 255)
    gd = np.minimum(cv2.distanceTransform(255-edge, cv2.DIST_L2, 3), 12)
    with pytest.raises(ValueError, match="Insufficient reliable"):
        supplement_weak_edges(p, gd, np.zeros((200, 200), np.float32))
