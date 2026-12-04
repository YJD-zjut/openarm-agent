"""Image-space completion of a cube top, retaining observed/inferred evidence."""
import math

PROMPT = """Estimate the complete red cube TOP face in this 640x480 wrist image.
Use visible edges, cube geometry, and supplied global or previous images when present.
Occlusion or image cropping does not by itself prevent estimation. Extrapolate straight
edges when evidence supports it. Coordinates use image-normalized units, u=1000*x/639,
v=1000*y/479. Off-image corners may be negative or above 1000; never clamp them.
Return JSON with target_visible (boolean), corners_1000 (four [u,v] pairs clockwise,
or null only if evidence is insufficient), corner_evidence (four entries each observed,
occluded_inferred, or offscreen_inferred, matching corner order; [] when null),
uncertainty_px (your estimated pixel uncertainty, not calibrated), and reason.
Mark inferred geometry honestly. Do not outline side faces. This is a read-only estimate."""


def validate_estimate(answer):
    if not isinstance(answer, dict) or type(answer.get("target_visible")) is not bool:
        raise ValueError("invalid_top_estimate")
    corners = answer.get("corners_1000")
    if corners is None:
        if answer.get("corner_evidence") != []:
            raise ValueError("unexpected_corner_evidence")
        return answer
    tags = answer.get("corner_evidence")
    if (not answer["target_visible"] or not isinstance(corners, list) or len(corners) != 4
            or not isinstance(tags, list) or len(tags) != 4):
        raise ValueError("invalid_top_corners")
    for point, tag in zip(corners, tags):
        if (not isinstance(point, list) or len(point) != 2
                or any(type(x) not in (int, float) or not math.isfinite(x) for x in point)
                or tag not in ("observed", "occluded_inferred", "offscreen_inferred")):
            raise ValueError("invalid_top_corner_evidence")
        outside = any(x < 0 or x > 1000 for x in point)
        if outside != (tag == "offscreen_inferred"):
            raise ValueError("offscreen_corner_evidence_mismatch")
    crosses = []
    for i in range(4):
        a,b,c = corners[i], corners[(i+1)%4], corners[(i+2)%4]
        crosses.append((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]))
    if not all(v > 0 for v in crosses):
        raise ValueError("top_corners_not_clockwise_convex")
    uncertainty = answer.get("uncertainty_px")
    if type(uncertainty) not in (float, int) or not math.isfinite(uncertainty) or uncertainty < 0:
        raise ValueError("invalid_top_uncertainty")
    return answer
