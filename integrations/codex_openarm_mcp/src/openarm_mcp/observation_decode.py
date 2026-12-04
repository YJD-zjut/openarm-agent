"""Thin validation/partial-result wrapper around the original RGB-D decoder.

Only four existing evidence modules are imported; no Agent/skill execution entry
is loaded. The original ObservationClient is NEVER used for HTTP transport here.
"""
import base64
from copy import deepcopy
import io
import math
from pathlib import Path
import re
import sys

from PIL import Image

from .errors import AdapterError

MAX_RESPONSE = 16 * 1024 * 1024
MAX_PIXELS = 1920 * 1080
CAMERAS = ("d415", "d435")
JOINT_NAMES = tuple(f"openarm_right_joint{i}" for i in range(1, 8))


def _legacy_client(camera, rgbd=False):
    # Fixed repository location; never a model/config-supplied module path.
    root = Path(__file__).resolve().parents[4] / "external" / "openarm_agent"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from openarm_agent.observation_client import ObservationClient
    if Path(sys.modules[ObservationClient.__module__].__file__).resolve() != root / "openarm_agent/observation_client.py":
        raise AdapterError("decoder_source_mismatch", "Unexpected observation decoder source.")
    return ObservationClient(camera=camera, rgbd=rgbd)


def preload_decoder():
    _legacy_client("d435")


def camera_id(value):
    if type(value) is not str or value.lower() not in CAMERAS:
        raise AdapterError("invalid_arguments", "Expected camera_name D415 or D435.")
    return value.lower()


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _stamp(value):
    return type(value) is int and value > 0


def decode_observation(payload, camera, *, source="robot_bridge", route=None):
    """Keep only components valid within THIS response; never fill missing fields.

    Full payloads use the unchanged legacy decoder, including its bounded depth
    decompression and 25 ms pair checks. Partial observations expose errors and
    unverified pairing rather than invented joints, intrinsics or depth bytes.
    """
    camera = camera_id(camera)
    if type(payload) is not dict:
        raise AdapterError("invalid_payload", "Expected a RobotBridge object.")
    result = {"camera_name": camera, "source": source, "route": route,
              "revision": None, "revision_origin": None, "verified": False,
              "freshness": "unknown", "valid": False, "status": "failed",
              "components": {}, "errors": {}, "pairing": "unverified",
              "extrinsics": None, "extrinsics_verified": False,
              "image_bytes": None, "depth_bytes": None}
    errors, components = result["errors"], result["components"]
    image = payload.get("image", payload if "data_base64" in payload else None)
    joints = payload.get("joint_state")
    meta = payload.get("rgbd")
    try:
        if (type(image) is not dict or image.get("encoding") != "jpeg"
                or image.get("camera_id", camera) != camera
                or type(image.get("camera_serial")) is not str or not image["camera_serial"]
                or not _stamp(image.get("received_unix_ns"))
                or not _finite(image.get("camera_timestamp_ms")) or image["camera_timestamp_ms"] <= 0
                or type(image.get("camera_timestamp_domain")) is not str
                or not image["camera_timestamp_domain"]):
            raise ValueError()
        encoded = image["data_base64"]
        if type(encoded) is not str or len(encoded) > MAX_RESPONSE:
            raise ValueError()
        jpeg = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(jpeg)) as picture:
            if picture.format != "JPEG" or not 0 < picture.width * picture.height <= MAX_PIXELS:
                raise ValueError()
            width, height = picture.size
            picture.load()  # Signature alone does not verify a complete JPEG.
        result["image_bytes"] = jpeg
        components["image"] = {k: deepcopy(image[k]) for k in ("encoding", "camera_id", "role", "camera_serial",
            "camera_timestamp_ms", "camera_timestamp_domain", "received_unix_ns") if k in image}
        components["image"].update(width=width, height=height)
    except Exception:
        errors["image"] = "missing_or_invalid_jpeg_or_timestamp"
    try:
        if (type(joints) is not dict or joints.get("name") != list(JOINT_NAMES)
                or type(joints.get("position")) is not list or len(joints["position"]) != 7
                or not all(_finite(v) for v in joints["position"])
                or not _stamp(joints.get("stamp_ns"))):
            raise ValueError()
        for field in ("velocity", "effort"):
            values = joints.get(field, [])
            if (type(values) is not list or len(values) not in (0, 7)
                    or not all(v is None or _finite(v) for v in values)):
                raise ValueError()
        if joints.get("received_unix_ns") is not None and not _stamp(joints["received_unix_ns"]):
            raise ValueError()
        components["joint_state"] = {k: deepcopy(joints[k]) for k in ("name", "position", "velocity", "effort",
            "stamp_ns", "received_unix_ns", "source_topic") if k in joints}
    except Exception:
        errors["joint_state"] = "missing_or_invalid_right_joint_state"
    try:
        intr = meta["intrinsics"]
        if (type(intr) is not dict or type(intr["width"]) is not int
                or type(intr["height"]) is not int or min(intr["width"], intr["height"]) <= 0
                or intr["width"] * intr["height"] > MAX_PIXELS
                or not all(_finite(intr[k]) for k in ("fx", "fy", "ppx", "ppy"))
                or intr["fx"] <= 0 or intr["fy"] <= 0
                or type(intr["model"]) is not str or not intr["model"]
                or type(intr["coeffs"]) is not list or len(intr["coeffs"]) > 16
                or not all(_finite(v) for v in intr["coeffs"])):
            raise ValueError()
        if "image" in components and (intr["width"], intr["height"]) != (width, height):
            raise ValueError()
        if (not _stamp(meta["received_unix_ns"]) or image is None
                or meta["received_unix_ns"] != image["received_unix_ns"]
                or meta["color_timestamp_ms"] != image["camera_timestamp_ms"]
                or meta["color_timestamp_domain"] != image["camera_timestamp_domain"]):
            raise ValueError()
        components["intrinsics"] = deepcopy(intr)
        components["rgbd_metadata"] = {k: deepcopy(meta[k]) for k in ("intrinsics", "depth_from_color", "received_unix_ns",
            "color_timestamp_ms", "color_timestamp_domain", "depth_timestamp_ms", "depth_timestamp_domain") if k in meta}
    except Exception:
        errors["intrinsics"] = "missing_or_invalid_intrinsics_or_color_association"
    supplied_revision = payload.get("revision")
    if supplied_revision is not None:
        expected = (f'{"global" if camera == "d415" else "local"}:'
                    f'{image.get("received_unix_ns")}:{joints.get("stamp_ns")}'
                    if type(image) is dict and type(joints) is dict else None)
        if (type(supplied_revision) is str and len(supplied_revision) < 180
                and re.fullmatch(r"(?:global|local):[0-9]+:[0-9]+", supplied_revision)
                and supplied_revision == expected):
            result.update(revision=supplied_revision, revision_origin="bridge")
        else:
            errors["revision"] = "revision_timestamp_or_camera_mismatch"
    elif "image" in components:
        # RGB-only endpoints do not issue a revision. This is explicitly derived.
        joint_stamp = joints.get("stamp_ns") if "joint_state" in components else "unpaired"
        result.update(revision=f'observation:{image["received_unix_ns"]}:{joint_stamp}',
                      revision_origin="derived_from_response_timestamps")
    else:
        errors["revision"] = "revision_unavailable"
    if "image" in components and "joint_state" in components:
        common_clock = image["camera_timestamp_domain"] in (
            "timestamp_domain.global_time", "timestamp_domain.system_time")
        skew = abs(joints["stamp_ns"] / 1e6 - image["camera_timestamp_ms"]) if common_clock else None
        result["joint_rgb_skew_ms"] = skew
        # Same bound as the existing RGB-D decoder; not an execution gate.
        if common_clock and skew <= 25 and "revision" not in errors:
            result["pairing"] = "rgb_joint_timestamp_checked"
        else:
            errors["pairing"] = "unverified_or_mismatched_clock"
    if "depth_m_f32le_zlib_base64" in payload:
        try:
            if errors or result["revision_origin"] != "bridge":
                raise ValueError()
            depth_from_color = meta.get("depth_from_color")
            if depth_from_color is not None:
                if (type(depth_from_color) is not dict
                        or type(depth_from_color.get("z_row")) is not list
                        or len(depth_from_color["z_row"]) != 3
                        or not all(_finite(v) for v in depth_from_color["z_row"])
                        or not _finite(depth_from_color.get("z_translation_m"))):
                    raise ValueError()
            snapshot = _legacy_client(camera, rgbd=True)._snapshot(payload)
            result["depth_bytes"] = snapshot.depth_images[camera]
            result["pairing"] = "legacy_rgbd_joint_timestamp_checked"
        except Exception:
            errors["depth"] = "invalid_depth_or_unpaired_rgbd"
    else:
        errors["depth"] = "depth_unavailable_in_this_response"
    result["valid"] = bool(components)
    result["status"] = "complete" if not errors else "partial" if result["valid"] else "failed"
    return result
