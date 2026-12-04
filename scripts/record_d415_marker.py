"""Record metric marker poses from a fixed D415 without sending robot commands."""
import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--marker-id', type=int, required=True)
    parser.add_argument('--dictionary', choices=['DICT_APRILTAG_36h11', 'DICT_4X4_1000'], default='DICT_APRILTAG_36h11')
    parser.add_argument('--size-mm', type=float, required=True, help='Measured outer edge of printed tag')
    parser.add_argument('--seconds', type=float, default=5.)
    parser.add_argument('--resolution', nargs=2, type=int, default=(640, 480), metavar=('WIDTH', 'HEIGHT'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not 0 < args.size_mm < 200 or not 0 < args.seconds <= 120:
        parser.error('Invalid marker size or duration')
    h = args.size_mm / 2000.
    corners = np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]])
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, args.dictionary))
    detector = cv2.aruco.ArucoDetector(dictionary)
    pipeline, cfg = rs.pipeline(), rs.config()
    cfg.enable_device(args.serial)
    cfg.enable_stream(rs.stream.color, *args.resolution, rs.format.bgr8, 30)
    args.output.mkdir()
    profile = pipeline.start(cfg)
    rows = []
    try:
        intr = profile.get_stream(rs.stream.color).as_video_stream_profile().get_intrinsics()
        camera = np.array([[intr.fx, 0, intr.ppx], [0, intr.fy, intr.ppy], [0, 0, 1.]])
        if intr.model not in (rs.distortion.none, rs.distortion.brown_conrady,
                              rs.distortion.inverse_brown_conrady):
            raise RuntimeError(f'Unsupported color distortion: {intr.model}')
        inverse = intr.model == rs.distortion.inverse_brown_conrady
        solve_camera = np.eye(3) if inverse else camera
        dist = None if inverse else np.asarray(intr.coeffs)
        deadline = time.monotonic() + args.seconds
        while time.monotonic() < deadline:
            frame = pipeline.wait_for_frames(2000).get_color_frame()
            if not frame:
                continue
            stamp = time.monotonic_ns()
            image = np.asanyarray(frame.get_data())
            vertices, ids, _ = detector.detectMarkers(image)
            row = dict(frame=frame.get_frame_number(), camera_ms=frame.get_timestamp(),
                       host_monotonic_ns=stamp)
            matches = [] if ids is None else np.flatnonzero(ids.ravel() == args.marker_id)
            if len(matches) == 1:
                pixels = vertices[matches[0]].reshape(4, 2)
                observations = pixels
                if inverse:
                    observations = np.array([rs.rs2_deproject_pixel_to_point(
                        intr, pixel.tolist(), 1.)[:2] for pixel in pixels])
                ok, rot, pos = cv2.solvePnP(corners, observations, solve_camera, dist,
                                           flags=cv2.SOLVEPNP_IPPE_SQUARE)
                if ok and pos[2, 0] > 0:
                    predicted = cv2.projectPoints(corners, rot, pos, solve_camera, dist)[0].reshape(4, 2)
                    residual = predicted - observations
                    if inverse:
                        residual *= [intr.fx, intr.fy]
                    row.update(marker_center_camera_m=pos.ravel().tolist(),
                               marker_rotation_camera_rotvec=rot.ravel().tolist(),
                               reprojection_rmse_equivalent_px=float(np.sqrt(np.mean(np.sum(residual**2, axis=1)))),
                               corners_px=pixels.tolist())
            if not rows or len(rows) % 30 == 0:
                cv2.imwrite(str(args.output / f'frame_{row["frame"]}.png'), image)
            rows.append(row)
    finally:
        pipeline.stop()
        (args.output / 'frames.json').write_text(json.dumps(rows, indent=2) + '\n')
    poses = [r['marker_center_camera_m'] for r in rows if 'marker_center_camera_m' in r]
    print(json.dumps(dict(frames=len(rows), detections=len(poses), marker_id=args.marker_id,
                          size_mm=args.size_mm, camera_serial=args.serial,
                          axis_std_mm=(np.std(poses, axis=0)*1000).tolist() if poses else None)))
    return 0 if poses else 1


if __name__ == '__main__':
    raise SystemExit(main())
