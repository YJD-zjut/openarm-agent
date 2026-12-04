"""Serve local ROS joint state and D435 RGB observations over a loopback HTTP socket."""
import argparse
import base64
from collections import deque
import json
import math
import zlib
import sys
import threading
from pathlib import Path
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import cv2
import numpy as np
import pyrealsense2 as rs
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState


class Observations:
    def __init__(self, node, serial, joint_topic):
        self.serial = serial
        self.node = node
        self.joint_topic = joint_topic
        self.joints = None
        self.joint_history = deque(maxlen=128)
        self.joint_lock = threading.Lock()
        self.subscription = node.create_subscription(
            JointState, self.joint_topic, self.receive_joints, qos_profile_sensor_data)

    def receive_joints(self, message):
        stamp = message.header.stamp
        names = [f'openarm_right_joint{index}' for index in range(1, 8)]
        if not all(name in message.name for name in names):
            return
        order = [message.name.index(name) for name in names]

        def select(values):
            if len(values) != len(message.name):
                return []
            return [values[i] if math.isfinite(values[i]) else None for i in order]

        positions = select(message.position)
        if len(positions) != 7 or any(value is None for value in positions):
            return
        self.joints = (time.monotonic(), time.time_ns(), {
            'source_topic': self.joint_topic,
            'stamp_ns': stamp.sec * 10**9 + stamp.nanosec,
            'name': names,
            'position': positions,
            'velocity': select(message.velocity),
            'effort': select(message.effort),
        })

        with self.joint_lock:
            self.joint_history.append(self.joints)

    def joint_at(self, target_ns):
        if self.node_uses_sim_time():
            return None
        with self.joint_lock:
            history = tuple(self.joint_history)
        recent = [dict(joints, received_unix_ns=received_ns)
                  for received, received_ns, joints in history
                  if time.monotonic() - received <= .25]
        return min(recent, key=lambda joint: abs(joint['stamp_ns'] - target_ns), default=None)

    def node_uses_sim_time(self):
        return self.node.get_parameter('use_sim_time').value

    def joint_state(self):
        latest = self.joints
        if latest is None or time.monotonic() - latest[0] > 1.:
            return None
        return latest[2]

    def image(self):
        pipeline, config = rs.pipeline(), rs.config()
        config.enable_device(self.serial)
        config.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
        pipeline.start(config)
        try:
            frame = None
            for _ in range(8):
                frame = pipeline.wait_for_frames(1000).get_color_frame()
            if not frame:
                raise RuntimeError('No color frame')
            return encode_image(
                self.serial, np.asanyarray(frame.get_data()), time.time_ns(),
                frame.get_timestamp(), str(frame.get_frame_timestamp_domain()))
        finally:
            pipeline.stop()


class CachedCamera:
    """Keep the camera stream warm and reject frames older than the cache limit."""
    def __init__(self, serial, geometry=None, *, grounded=False):
        self.serial = serial
        self.geometry = geometry
        self.grounded = grounded
        self.latest = None
        self.stop_camera = threading.Event()
        self.camera_worker = threading.Thread(target=self.read_camera, daemon=True)
        self.camera_worker.start()

    def read_camera(self):
        while not self.stop_camera.is_set():
            pipeline, config = rs.pipeline(), rs.config()
            config.enable_device(self.serial)
            config.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
            if self.geometry is not None or self.grounded:
                config.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
            started = False
            try:
                profile = pipeline.start(config)
                started = True
                align = rs.align(rs.stream.color) if self.geometry is not None or self.grounded else None
                scale = profile.get_device().first_depth_sensor().get_depth_scale() if align else None
                for _ in range(7):
                    if self.stop_camera.is_set():
                        return
                    pipeline.wait_for_frames(1000)
                while not self.stop_camera.is_set():
                    frames = pipeline.wait_for_frames(1000)
                    received_mono, received_ns = time.monotonic(), time.time_ns()
                    source_depth = frames.get_depth_frame() if self.grounded else None
                    if align:
                        try:
                            frames = align.process(frames)
                        except RuntimeError:
                            if not self.grounded:
                                raise
                            source_depth = None
                    frame = frames.get_color_frame()
                    depth = frames.get_depth_frame() if align else None
                    if frame and (self.geometry is None or depth):
                        if self.grounded and not source_depth:
                            depth = None
                        meta = rgbd_metadata(frame, source_depth, received_ns) if self.grounded else None
                        self.latest = (
                            received_mono, received_ns, frame.get_timestamp(),
                            str(frame.get_frame_timestamp_domain()),
                            np.asanyarray(frame.get_data()).copy(),
                            np.asanyarray(depth.get_data()).astype(np.float32) * scale if depth else None,
                            meta,
                        )
            except RuntimeError:
                pass
            finally:
                self.latest = None
                if started:
                    try:
                        pipeline.stop()
                    except RuntimeError:
                        pass
            self.stop_camera.wait(.5)

    def fresh_frame(self):
        latest = self.latest
        if latest is None or time.monotonic() - latest[0] > .25:
            raise RuntimeError(f'Camera {self.serial} frame unavailable or older than 250 ms')
        return latest

    def image(self, *, include_geometry=False):
        _, received_ns, camera_ms, domain, pixels, depth_m, _ = self.fresh_frame()
        image = encode_image(self.serial, pixels, received_ns, camera_ms, domain)
        if include_geometry and self.geometry is not None:
            image['detections'] = self.geometry.detect(pixels, depth_m, received_ns)
        return image

    def close(self):
        self.stop_camera.set()
        self.camera_worker.join()


def rgbd_metadata(color, depth, received_ns):
    intr = color.profile.as_video_stream_profile().get_intrinsics()
    # The SDK aligns pixel locations but retains the originating Z16 sample.
    extrinsic = color.profile.get_extrinsics_to(depth.profile) if depth else None
    depth_from_color = ({
        'z_row': np.asarray(extrinsic.rotation).reshape(3, 3, order='F')[2].tolist(),
        'z_translation_m': float(extrinsic.translation[2]),
    } if extrinsic else None)
    return {
        'depth_from_color': depth_from_color,
        'intrinsics': {
            'width': intr.width, 'height': intr.height, 'fx': intr.fx, 'fy': intr.fy,
            'ppx': intr.ppx, 'ppy': intr.ppy, 'model': str(intr.model),
            'coeffs': list(intr.coeffs),
        },
        'received_unix_ns': received_ns,
        'color_timestamp_ms': color.get_timestamp(),
        'color_timestamp_domain': str(color.get_frame_timestamp_domain()),
        'depth_timestamp_ms': depth.get_timestamp() if depth else None,
        'depth_timestamp_domain': str(depth.get_frame_timestamp_domain()) if depth else None,
    }


def encode_image(serial, pixels, received_ns, camera_ms, domain):
    ok, jpeg = cv2.imencode('.jpg', pixels)
    if not ok:
        raise RuntimeError('Cannot encode color frame')
    return {
        'encoding': 'jpeg',
        'camera_serial': serial,
        'camera_timestamp_ms': camera_ms,
        'camera_timestamp_domain': domain,
        'received_unix_ns': received_ns,
        'data_base64': base64.b64encode(jpeg).decode('ascii'),
    }


def make_handler(observations, wrist_camera=None, global_camera=None, grounding=None, target_diagnostics=None):
    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, payload):
            data = json.dumps(payload, allow_nan=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == '/health':
                self.respond(HTTPStatus.OK, {
                    'mode': 'read_only', 'joint_state_fresh': observations.joint_state() is not None})
                return
            request = urlsplit(self.path)
            if request.path in ('/observation/local_rgbd', '/observation/global_rgbd'):
                try:
                    camera_id = 'd415' if request.path.endswith('global_rgbd') else 'd435'
                    camera = global_camera if camera_id == 'd415' else wrist_camera
                    if request.query or camera is None or not camera.grounded:
                        raise ValueError('global_rgbd_not_configured' if camera_id == 'd415' else 'local_rgbd_not_configured')
                    _, ns, ms, domain, pixels, depth, meta = camera.fresh_frame()
                    if depth is None or domain not in ('timestamp_domain.global_time', 'timestamp_domain.system_time'):
                        raise ValueError('aligned_depth_or_common_clock_unavailable')
                    joints = observations.joint_at(int(ms * 1e6))
                    if joints is None or abs(joints['stamp_ns'] - int(ms * 1e6)) > 25_000_000:
                        raise ValueError('joint_state_not_paired_with_color')
                    image = encode_image(camera.serial, pixels, ns, ms, domain)
                    image.update(camera_id=camera_id, role='global' if camera_id == 'd415' else 'wrist')
                    self.respond(HTTPStatus.OK, {
                        'image': image, 'joint_state': joints, 'rgbd': meta,
                        'revision': f'{"global" if camera_id == "d415" else "local"}:{ns}:{joints["stamp_ns"]}',
                        'depth_m_f32le_zlib_base64': base64.b64encode(
                            zlib.compress(depth.astype('<f4', copy=False).tobytes(), 1)).decode('ascii'),
                    })
                except (RuntimeError, ValueError, cv2.error) as error:
                    self.respond(HTTPStatus.SERVICE_UNAVAILABLE, {'error': str(error)})
                return
            if request.path == '/diagnostics/local_target_plane':
                failure = {'usable_for_action': False, 'approach_path_observed': False,
                           'target_plane_distance_m': None}
                if target_diagnostics is None:
                    self.respond(HTTPStatus.SERVICE_UNAVAILABLE, {
                        **failure, 'error': 'target_plane_diagnostics_not_configured'})
                    return
                try:
                    if len(request.query) > 1024:
                        raise ValueError('target_query_too_long')
                    fields = parse_qs(request.query, strict_parsing=True, max_num_fields=2)
                    if (set(fields) not in ({'revision', 'polygon_px'}, {'revision', 'bbox_px'})
                            or any(len(values) != 1 for values in fields.values())):
                        raise ValueError('target_query_requires_revision_and_one_selection')
                    selection_kind = 'bbox_px' if 'bbox_px' in fields else 'polygon_px'
                    result = target_diagnostics.measure(fields['revision'][0],
                                                        json.loads(fields[selection_kind][0]),
                                                        time.monotonic(), selection_kind=selection_kind)
                except LookupError as error:
                    self.respond(HTTPStatus.GONE, {**failure, 'error': str(error)})
                except (TypeError, ValueError, cv2.error) as error:
                    self.respond(HTTPStatus.UNPROCESSABLE_ENTITY, {**failure, 'error': str(error)})
                else:
                    self.respond(HTTPStatus.OK, result)
                return
            if request.path == '/observation/local_grounded':
                if request.query not in ('', 'render=raw'):
                    self.respond(HTTPStatus.BAD_REQUEST, {'error': 'unknown_grounded_render_mode'})
                    return
                render_overlay = not request.query
                if grounding is None:
                    self.respond(HTTPStatus.SERVICE_UNAVAILABLE, {
                        'usable_for_action': False, 'error': 'local_grounding_not_configured'})
                    return
                try:
                    captured, received_ns, camera_ms, domain, pixels, depth, meta = wrist_camera.fresh_frame()
                    target_ns = (int(camera_ms * 1e6)
                                 if domain in ('timestamp_domain.global_time', 'timestamp_domain.system_time')
                                 and math.isfinite(camera_ms) else received_ns)
                    joints = observations.joint_at(target_ns)
                    overlay, result = grounding.evaluate(pixels, depth, meta, joints, time.time_ns())
                    image = encode_image(wrist_camera.serial, overlay if render_overlay else pixels,
                                         received_ns, camera_ms, domain)
                    image.update(camera_id='d435', role='wrist', rendered_grounding=render_overlay)
                    stamp = joints['stamp_ns'] if joints is not None else 'unpaired'
                    revision = f'local:{received_ns}:{stamp}'
                    if target_diagnostics is not None:
                        target_diagnostics.remember(revision, captured, depth, meta,
                                                    state_paired=result['T_base_tcp'] is not None,
                                                    rgb=pixels, base_tcp=result['T_base_tcp'])
                    self.respond(HTTPStatus.OK, {'image': image, 'grounding': result, 'joint_state': joints,
                                                 'revision': revision})
                except (RuntimeError, ValueError, cv2.error) as error:
                    self.respond(HTTPStatus.SERVICE_UNAVAILABLE, {
                        'usable_for_action': False, 'error': 'grounded_observation_unavailable',
                        'detail': str(error)})
                return
            routes = {
                '/camera': ('d435', False), '/observation': ('d435', True),
                '/camera/global': ('d415', False), '/observation/global': ('d415', True),
            }
            if self.path not in routes:
                self.respond(HTTPStatus.NOT_FOUND, {'error': 'unknown_endpoint'})
                return
            camera_id, include_joints = routes[self.path]
            camera = global_camera if camera_id == 'd415' else (wrist_camera or observations)
            if camera is None:
                self.respond(HTTPStatus.SERVICE_UNAVAILABLE, {'error': 'global_camera_not_configured'})
                return
            if include_joints and observations.joint_state() is None:
                self.respond(HTTPStatus.SERVICE_UNAVAILABLE, {'error': 'joint_state_missing_or_stale'})
                return
            try:
                image = (camera.image(include_geometry=True)
                         if camera_id == 'd415' and include_joints else camera.image())
                image['camera_id'] = camera_id
                image['role'] = 'global' if camera_id == 'd415' else 'wrist'
            except (RuntimeError, cv2.error) as error:
                self.respond(HTTPStatus.SERVICE_UNAVAILABLE,
                             {'error': 'camera_unavailable', 'detail': str(error)})
                return
            if not include_joints:
                self.respond(HTTPStatus.OK, image)
                return
            joints = observations.joint_state()
            if joints is None:
                self.respond(HTTPStatus.SERVICE_UNAVAILABLE, {'error': 'joint_state_missing_or_stale'})
                return
            payload = {'image': image, 'joint_state': joints}
            if camera_id == 'd415' and 'detections' in image:
                payload['detections'] = image.pop('detections')
                payload['localization_status'] = ('provisional' if payload['detections']
                                                  else 'no_qualified_candidate')
            self.respond(HTTPStatus.OK, payload)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=18765)
    parser.add_argument('--camera-serial', default='216322071123')
    parser.add_argument('--joint-topic', default='/joint_states')
    parser.add_argument('--persistent-camera', action='store_true')
    parser.add_argument('--wrist-rgbd', action='store_true', help='Enable paired right-wrist RGB-D observation')
    parser.add_argument('--global-camera-serial')
    parser.add_argument('--global-rgbd', action='store_true', help='Enable paired chest D415 RGB-D read-only observations')
    parser.add_argument('--global-calibration', type=Path)
    parser.add_argument('--global-table', type=Path)
    parser.add_argument('--local-grounding-urdf', type=Path)
    parser.add_argument('--wrist-extrinsic-review', type=Path)
    parser.add_argument('--wrist-mount-id')
    parser.add_argument('--wrist-diagnostic-fit', type=Path)
    args = parser.parse_args()
    grounding = None
    if args.local_grounding_urdf:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
        from wrist_grounding import WristGrounding
        grounding = WristGrounding(args.camera_serial, args.local_grounding_urdf,
                                   args.wrist_extrinsic_review, args.wrist_mount_id)
    elif args.wrist_extrinsic_review or args.wrist_mount_id:
        parser.error('Wrist extrinsic review requires --local-grounding-urdf')
    target_diagnostics = None
    if args.wrist_diagnostic_fit:
        if grounding is None or args.camera_serial != '216322071123':
            parser.error('Target diagnostics require grounded observations for D435 216322071123')
        from wrist_target_diagnostics import WristTargetDiagnostics
        target_diagnostics = WristTargetDiagnostics(args.wrist_diagnostic_fit)
    geometry = None
    if args.global_calibration or args.global_table:
        if not (args.global_camera_serial and args.global_calibration and args.global_table):
            parser.error('Global localization requires camera serial, calibration and table files')
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
        from d415_global_candidates import GlobalCandidates
        geometry = GlobalCandidates(args.global_calibration, args.global_table, args.global_camera_serial)
    rclpy.init()
    node = rclpy.create_node('readonly_robot_bridge')
    observations = Observations(node, args.camera_serial, args.joint_topic)
    wrist_camera = (CachedCamera(args.camera_serial, grounded=grounding is not None or args.wrist_rgbd)
                    if args.persistent_camera or grounding or args.wrist_rgbd else None)
    global_camera = CachedCamera(args.global_camera_serial, geometry, grounded=args.global_rgbd) if args.global_camera_serial else None
    def spin():
        try:
            rclpy.spin(node)
        except ExternalShutdownException:
            pass

    worker = threading.Thread(target=spin, daemon=True)
    worker.start()
    try:
        with HTTPServer(('127.0.0.1', args.port), make_handler(observations, wrist_camera, global_camera, grounding, target_diagnostics)) as server:
            print(f'Listening on http://127.0.0.1:{args.port}', flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for camera in (wrist_camera, global_camera):
            if camera is not None:
                camera.close()
        rclpy.try_shutdown()
        worker.join()
        node.destroy_node()


if __name__ == '__main__':
    main()
