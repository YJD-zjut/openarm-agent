#!/usr/bin/env python3
"""RGB-only held-out annotation collector; no robot command interface."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from perception.wrist_top_face import detect_red_top_face_candidate


def evaluate(image, points):
    polygon = np.asarray(points, dtype=np.float32)
    if polygon.shape != (4, 2) or not cv2.isContourConvex(polygon.reshape(-1, 1, 2)):
        raise ValueError("Click four corners in perimeter order")
    if abs(cv2.contourArea(polygon)) < 100:
        raise ValueError("Annotated polygon is too small")
    transform = cv2.getPerspectiveTransform(
        np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32), polygon)
    center = cv2.perspectiveTransform(np.array([[[.5, .5]]], np.float32), transform)[0, 0]
    result = {"manual_polygon_px": polygon.tolist(), "manual_center_px": center.tolist()}
    try:
        candidate = detect_red_top_face_candidate(image)
    except ValueError as exc:
        return {**result, "detected": False, "detection_failure": str(exc)}
    variants = [np.roll(p, shift, axis=0) for p in
                (candidate.polygon_px, candidate.polygon_px[::-1]) for shift in range(4)]
    corner_rmse = min(float(np.sqrt(np.mean(np.sum((p - polygon) ** 2, axis=1))))
                      for p in variants)
    return {**result, "detected": True,
            "candidate_polygon_px": candidate.polygon_px.tolist(),
            "candidate_center_px": candidate.center_px.tolist(),
            "center_error_px": float(np.linalg.norm(candidate.center_px - center)),
            "corner_rmse_px": corner_rmse,
            "mask_touches_frame": candidate.mask_touches_frame,
            "note": "Mask border contact does not prove top-face cropping; RGB candidate only."}


def main():
    import pyrealsense2 as rs
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", default="216322071123")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    pipeline, config = rs.pipeline(), rs.config()
    config.enable_device(args.serial)
    config.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
    pipeline.start(config)
    window = "Wrist top-face validation (NO MOTION)"
    frozen = None
    points = []
    metadata = {}
    count = 0
    message = "C freeze | Q quit"

    def click(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and frozen is not None and len(points) < 4:
            points.append([x, y])

    cv2.namedWindow(window)
    cv2.setMouseCallback(window, click)
    try:
        while True:
            # Drain the stream even during annotation so the next freeze is fresh.
            frame = pipeline.wait_for_frames(3000).get_color_frame()
            if not frame:
                continue
            raw = np.asanyarray(frame.get_data()).copy()
            display = raw.copy() if frozen is None else frozen.copy()
            for i, point in enumerate(points):
                cv2.circle(display, tuple(point), 4, (0, 255, 0), -1)
                cv2.putText(display, str(i + 1), tuple(point), 0, .6, (255, 255, 255), 1)
            cv2.putText(display, f"Saved {count} | {message}", (8, 465), 0, .45, (0, 255, 0), 1)
            if frozen is not None:
                cv2.putText(display, f"Corners: {len(points)}/4", (8, 440), 0, .55, (0, 255, 0), 1)
            cv2.imshow(window, display)
            key = cv2.waitKey(10) & 0xff
            if key in (ord("q"), 27) or cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key == ord("c"):
                frozen, points = raw.copy(), []
                intr = frame.profile.as_video_stream_profile().intrinsics
                metadata = {"serial": args.serial, "frame_number": frame.get_frame_number(),
                            "camera_timestamp_ms": frame.get_timestamp(),
                            "timestamp_domain": str(frame.get_frame_timestamp_domain()),
                            "host_capture_time": datetime.now(timezone.utc).isoformat(),
                            "host_monotonic_s": time.monotonic(),
                            "intrinsics": {"fx": intr.fx, "fy": intr.fy, "ppx": intr.ppx,
                                           "ppy": intr.ppy, "coeffs": list(intr.coeffs),
                                           "model": str(intr.model), "width": intr.width,
                                           "height": intr.height},
                            "depth_available": False, "robot_state_synchronized": False,
                            "automatic_motion_authorized": False,
                            "detector_parameters": {"min_saturation": 90}}
                message = "Click 4 top corners in order | S save | R reset"
            if key == ord("r"):
                points = []
                message = "Click 4 corners around the top face | S save"
            if key == ord("s") and frozen is not None:
                try:
                    result = evaluate(frozen, points)
                except ValueError as exc:
                    message = f"Need 4 corners in perimeter order ({len(points)}/4); R retry"
                    print(str(exc), flush=True)
                    continue
                stem = args.output / f"sample_{count:03d}"
                if not cv2.imwrite(str(stem.with_suffix(".png")), frozen):
                    raise RuntimeError("Image save failed")
                with stem.with_suffix(".json").open("x") as handle:
                    json.dump({**metadata, **result}, handle, indent=2)
                print(f"Saved {stem}: {result}", flush=True)
                count += 1
                frozen, points = None, []
                message = "C freeze next position | Q quit"
    finally:
        pipeline.stop()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
