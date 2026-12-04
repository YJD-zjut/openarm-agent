"""Read-only RobotSnapshot adapter for the lab gateway over a local SSH tunnel."""
import base64
import json
import math
import zlib
from datetime import datetime, timezone
from urllib.request import ProxyHandler, build_opener

from .bridge import RobotSnapshot
from .easg import ApproachObservation, Clearance

_MAX_RESPONSE = 16 * 1024 * 1024


class ObservationClient:
    def __init__(self, port=18765, *, camera="d435", fk=None, rgbd=False):
        paths = {"d435": "/observation", "d415": "/observation/global"}
        if rgbd:
            paths = {"d435": "/observation/local_rgbd", "d415": "/observation/global_rgbd"}
        self.rgbd = rgbd
        self.port = port
        self.fk = fk
        self.camera = camera
        self.url = f"http://127.0.0.1:{port}{paths[camera]}"
        self.opener = build_opener(ProxyHandler({}))

    def select_camera(self, camera):
        """Select a read-only observation source; never moves an arm."""
        if camera not in ('d415','d435'):
            raise ValueError('unknown_observation_camera')
        paths = ({'d415':'/observation/global_rgbd','d435':'/observation/local_rgbd'}
                 if self.rgbd else {'d415':'/observation/global','d435':'/observation'})
        self.camera = camera
        self.url = f'http://127.0.0.1:{self.port}{paths[camera]}'

    def observe(self, *, timeout: float) -> RobotSnapshot:
        return self._snapshot(self._read(self.url, timeout))

    def _read(self, url, timeout):
        with self.opener.open(url, timeout=timeout) as response:
            payload = response.read(_MAX_RESPONSE + 1)
        if len(payload) > _MAX_RESPONSE:
            raise ValueError("Observation response exceeds size limit")

        return json.loads(payload)

    def _snapshot(self, observation):
        image = observation["image"]
        joints = observation["joint_state"]
        if image.get("camera_id", self.camera) != self.camera:
            raise ValueError("Unexpected camera ID")
        received_ns = image["received_unix_ns"]
        joint_ns = joints["stamp_ns"]
        if any(type(stamp) is not int or stamp <= 0 for stamp in (received_ns, joint_ns)):
            raise ValueError("Invalid camera or joint timestamp")
        if image["encoding"] != "jpeg":
            raise ValueError("Expected JPEG camera image")
        jpeg = base64.b64decode(image["data_base64"], validate=True)
        if not jpeg.startswith(b"\xff\xd8"):
            raise ValueError("Invalid JPEG signature")

        names, positions = joints["name"], joints["position"]
        if (len(names) != 7 or len(positions) != 7 or len(set(names)) != 7
                or any(not isinstance(name, str) or not name for name in names)
                or any(type(angle) not in (int, float) or not math.isfinite(angle)
                       for angle in positions)):
            raise ValueError("Expected seven distinct joints with finite positions")
        detections = observation.get("detections", [])
        if not isinstance(detections, list):
            raise ValueError("Expected a detection list")
        for candidate in detections:
            if (not isinstance(candidate, dict)
                    or type(candidate.get("received_unix_ns")) is not int
                    or candidate["received_unix_ns"] != received_ns):
                raise ValueError("Detection timestamp does not match the image")
            center = candidate.get("center_base_xyz_m")
            if (not isinstance(center, list) or len(center) != 3
                    or any(type(value) not in (int, float) or not math.isfinite(value)
                           for value in center)
                    or any(not isinstance(candidate.get(key), str) or not candidate[key]
                           for key in ("object_id", "frame_id"))
                    or not isinstance(candidate.get("quality"), dict)
                    or any(type(candidate.get(key)) is not bool
                           for key in ("base_frame_verified", "usable_for_motion"))):
                raise ValueError("Invalid 3D detection")
        metadata = {key: value for key, value in image.items() if key != "data_base64"}
        state = {"joint_state": joints, "camera": {self.camera: metadata}}
        depths = {}
        revision = f"observation:{received_ns}:{joint_ns}"
        if self.rgbd:
            meta = observation["rgbd"]
            intr = meta['intrinsics']
            width, height = intr['width'], intr['height']
            if (type(width) is not int or type(height) is not int
                    or not 0 < width * height <= 1920 * 1080):
                raise ValueError('invalid_depth_dimensions')
            if (meta['received_unix_ns'] != received_ns
                    or meta['color_timestamp_ms'] != image['camera_timestamp_ms']
                    or meta['color_timestamp_domain'] not in ('timestamp_domain.global_time', 'timestamp_domain.system_time')
                    or meta['color_timestamp_domain'] != meta['depth_timestamp_domain']
                    or not all(type(meta[k]) in (int, float) and math.isfinite(meta[k])
                               for k in ('color_timestamp_ms', 'depth_timestamp_ms'))
                    or abs(meta['color_timestamp_ms']-meta['depth_timestamp_ms']) > 25
                    or abs(joint_ns/1e6-meta['color_timestamp_ms']) > 25):
                raise ValueError('rgbd_or_joint_timestamps_unpaired')
            # Bound decompression before allocating/accepting a depth array.
            packed = base64.b64decode(observation['depth_m_f32le_zlib_base64'], validate=True)
            decoder = zlib.decompressobj()
            try:
                raw = decoder.decompress(packed, width * height * 4 + 1)
            except zlib.error as error:
                raise ValueError('invalid_aligned_depth_payload') from error
            if (len(raw) != width * height * 4 or not decoder.eof
                    or decoder.unused_data or decoder.unconsumed_tail):
                raise ValueError('invalid_aligned_depth_payload')
            source_revision = observation.get('revision')
            if not isinstance(source_revision, str) or not source_revision:
                raise ValueError('rgbd_revision_missing')
            revision = source_revision
            state['rgbd'] = {self.camera: dict(meta, source_revision=source_revision,
                                             snapshot_revision=source_revision)}
            depths[self.camera] = raw
        return RobotSnapshot(
            revision=revision,
            captured_at=datetime.fromtimestamp(received_ns / 1e9, tz=timezone.utc),
            robot_state=state,
            images={self.camera: jpeg},
            detections=detections,
            camera_id=self.camera,
            tcp_fk=self.fk(joints) if self.fk else None,
            depth_images=depths,
        )

    def observe_grounded(self, *, timeout):
        """Read fresh EASG evidence and retain the image used for the proposal."""
        if self.camera != "d435":
            raise ValueError("Local grounding requires D435")
        url = self.url.rsplit("/", 1)[0] + "/observation/local_grounded"
        data = self._read(url, timeout)
        snapshot = self._snapshot(data)
        grounding = data["grounding"]
        if not isinstance(grounding, dict):
            raise ValueError("Invalid grounded metadata")
        revision = data.get("revision")
        if revision is None:
            revision = snapshot.revision.replace("observation:", "local:", 1)
        elif type(revision) not in (str, int) or not str(revision):
            raise ValueError("Invalid grounded revision")
        revision = str(revision)
        certificate = grounding.get("clearance")
        clearance = None
        if isinstance(certificate, dict):
            segment = certificate.get("delta_tcp_m")
            certified_revision = certificate.get("revision")
            if (type(certified_revision) in (str, int)
                    and isinstance(segment, list) and len(segment) == 3
                    and all(type(value) in (int, float) and math.isfinite(value) for value in segment)):
                clearance = Clearance(str(certified_revision), tuple(segment),
                                      certificate.get("clear") is True)
        targets = tuple(
            detection["object_id"] for detection in snapshot.detections
            if detection["frame_id"] == grounding.get("base_frame")
            and detection["base_frame_verified"]
            and detection["usable_for_motion"]
        )
        evidence = ApproachObservation(
            revision, snapshot.captured_at, grounding.get("extrinsic_review_status"),
            grounding.get("T_base_tcp"), clearance, target_ids=targets,
        )
        return evidence, snapshot.images["d435"], data
