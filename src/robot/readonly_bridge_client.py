"""Adapt the laptop's read-only HTTP observation to the Agent snapshot contract."""
import base64
import binascii
import json
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from uuid import uuid4


class ReadOnlyRobotBridgeClient:
    def __init__(self, snapshot_factory, base_url="http://127.0.0.1:18765", *, camera="d435"):
        self.snapshot_factory = snapshot_factory
        paths = {"d435": "/observation", "d415": "/observation/global"}
        if camera not in paths:
            raise ValueError(f"Unknown camera: {camera}")
        self.camera = camera
        self.observation_url = base_url.rstrip("/") + paths[camera]

    def observe(self, *, timeout: float):
        try:
            with urlopen(self.observation_url, timeout=timeout) as response:
                payload = json.load(response)
        except HTTPError as error:
            try:
                detail = json.load(error).get("error", "observation_failed")
            except (ValueError, AttributeError):
                detail = "observation_failed"
            finally:
                error.close()
            raise ConnectionError(f"RobotBridge HTTP {error.code}: {detail}") from error
        except URLError as error:
            if isinstance(error.reason, TimeoutError):
                raise TimeoutError("RobotBridge observation timed out") from error
            raise ConnectionError(f"RobotBridge unavailable: {error.reason}") from error
        except ValueError as error:
            raise ConnectionError("Invalid RobotBridge JSON") from error

        try:
            image = payload["image"]
            received_ns = image["received_unix_ns"]
            captured_at = datetime.fromtimestamp(received_ns / 10**9, tz=timezone.utc)
            if image.get("camera_id", self.camera) != self.camera:
                raise ValueError("Unexpected observation camera")
            if image["encoding"] != "jpeg":
                raise ValueError("Expected JPEG")
            jpeg = base64.b64decode(image["data_base64"], validate=True)
            if not jpeg.startswith(b"\xff\xd8"):
                raise ValueError("Missing JPEG start marker")
            robot_state = {
                "joint_state": dict(payload["joint_state"]),
                "camera": {key: image[key] for key in (
                    "camera_serial", "received_unix_ns",
                    "camera_timestamp_ms", "camera_timestamp_domain",
                )},
            }
        except (KeyError, TypeError, ValueError, OverflowError, binascii.Error) as error:
            raise ConnectionError("Invalid RobotBridge observation payload") from error

        return self.snapshot_factory(
            revision=uuid4().hex,
            captured_at=captured_at,
            robot_state=robot_state,
            images={self.camera: jpeg},
            detections=payload.get("detections", []),
        )
