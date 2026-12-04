#!/usr/bin/env python3
"""Capture a fresh RGB probe sample with the frozen fixed-view detector."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np
import pyrealsense2 as rs

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from perception.reference_face_detector import detect_reference_face


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    reference = json.loads(args.reference.read_text())
    pipeline, config = rs.pipeline(), rs.config()
    config.enable_device("216322071123")
    config.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
    profile = pipeline.start(config)
    try:
        started = time.monotonic()
        frame = None
        while time.monotonic()-started < 5:
            frame = pipeline.wait_for_frames(3000).get_color_frame()
        image = np.asanyarray(frame.get_data()).copy()
        captured = time.monotonic()
        info = {"camera_serial":"216322071123", "host_capture_monotonic":captured,
                "request_started_monotonic":started, "frame_number":frame.get_frame_number(),
                "camera_timestamp_ms":frame.get_timestamp(),
                "timestamp_domain":str(frame.get_frame_timestamp_domain()),
                "reference_sha256":hashlib.sha256(args.reference.read_bytes()).hexdigest(),
                "detector_sha256":hashlib.sha256((ROOT/"src/perception/reference_face_detector.py").read_bytes()).hexdigest(),
                "depth_available":False}
        intr = frame.profile.as_video_stream_profile().intrinsics
        info["intrinsics"] = {"fx":intr.fx,"fy":intr.fy,"ppx":intr.ppx,"ppy":intr.ppy,
                              "coeffs":list(intr.coeffs),"width":intr.width,"height":intr.height}
        sensor = profile.get_device().first_color_sensor()
        info["camera_settings"] = {}
        for option in (rs.option.exposure, rs.option.gain, rs.option.white_balance,
                       rs.option.enable_auto_exposure, rs.option.enable_auto_white_balance):
            if sensor.supports(option):
                info["camera_settings"][str(option)] = sensor.get_option(option)
    finally:
        pipeline.stop()
    if not cv2.imwrite(str(args.output/"rgb.png"), image):
        raise IOError("RGB save failed")
    metadata_path=args.output/"frame_metadata.json"
    temporary=args.output/"frame_metadata.tmp"
    temporary.write_text(json.dumps(info,indent=2))
    temporary.replace(metadata_path)
    try:
        result = detect_reference_face(image, reference["top_face_polygon_px"], edge_mode="per_edge")
        info.update(detected=True, center_px=result.center_px.tolist(), polygon_px=result.polygon_px.tolist(),
                    reliable_edges=result.reliable_edges,
                    edge_distances_px=result.edge_distances_px,
                    edge_support_fractions=result.edge_support_fractions)
    except ValueError as exc:
        info.update(detected=False, reason=str(exc))
    (args.output/"capture.json").write_text(json.dumps(info, indent=2))
    print(json.dumps(info), flush=True)
    return 0 if info["detected"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
