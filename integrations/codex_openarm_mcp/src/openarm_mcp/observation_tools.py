"""Read-only tool implementation. No Agent, ROS, FK or skill execution."""
import base64
from copy import deepcopy
import re

from mcp import types

from .bridge_reader import BridgeReader
from .contracts import OBSERVATION_TOOL_NAMES
from .errors import AdapterError
from .observation_decode import camera_id
from .snapshot_store import SnapshotStore, public_snapshot


def decision_metadata(value):
    """Omit diagnostic point samples, not images, timestamps or validity facts."""
    omitted={'base_xyz_samples_m','tcp_xyz_samples_m','corrected_optical_xyz_samples_m',
             'source_files_sha256'}
    if isinstance(value,dict):
        return {k:decision_metadata(v) for k,v in value.items() if k not in omitted}
    if isinstance(value,list):return [decision_metadata(v) for v in value]
    return value


def tool_schema(name):
    props = {"snapshot_id": {"type": "string", "pattern": "^[0-9a-f]{32}$"}}
    if name == "get_robot_snapshot":
        props['detail']={'type':'string','enum':['full','decision'],'default':'decision',
            'description':'decision retains both current RGB images, depth resource links, timestamps and essential evidence. Reuse execute_skill post_motion_observation; full data remains readable by snapshot_id.'}
        props['reference_bundle_id'] = {'type':'string','pattern':'^[a-zA-Z0-9_-]{1,80}$',
            'description':'Optional earlier completed same-driver task bundle for conditional temporal evidence. Default uses current retained-state execution source; never replays robot actions.'}
        props["camera_names"] = {"type": "array", "items": {"type": "string", "enum": ["D415", "D435", "d415", "d435"]},
                                 "minItems": 1, "maxItems": 2, "uniqueItems": True}
        required = []
    else:
        props["camera_name"] = {"type": "string", "enum": ["D415", "D435", "d415", "d435"]}
        required = [] if name == "get_robot_state" else ["camera_name"]
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


class ObservationTools:
    def __init__(self, reader=None, store=None):
        self.reader = reader if reader is not None else BridgeReader()
        self.store = store if store is not None else SnapshotStore()
        self.last_read_succeeded = None
        self.state_evidence = None
        self.decision_evidence = None

    def _get(self, name, arguments):
        if name not in OBSERVATION_TOOL_NAMES or type(arguments) is not dict:
            raise AdapterError("invalid_arguments", "Invalid observation request.")
        allowed = {"snapshot_id", "camera_names" if name == "get_robot_snapshot" else "camera_name"}
        if name == 'get_robot_snapshot':
            allowed.update(('reference_bundle_id','detail'))
            if arguments.get('detail','full') not in ('full','decision'):raise AdapterError('invalid_arguments','Unknown snapshot detail.')
        if set(arguments) - allowed:
            raise AdapterError("invalid_arguments", "Unexpected observation argument.")
        if name == "get_robot_snapshot":
            values = arguments.get("camera_names", ["D415", "D435"])
            if type(values) is not list or not 1 <= len(values) <= 2:
                raise AdapterError("invalid_arguments", "Expected one or two camera names.")
            cameras = [camera_id(v) for v in values]
            if len(set(cameras)) != len(cameras):
                raise AdapterError("invalid_arguments", "Camera names must be distinct.")
        else:
            if name != "get_robot_state" and "camera_name" not in arguments:
                raise AdapterError("invalid_arguments", "camera_name is required.")
            cameras = [camera_id(arguments.get("camera_name", "D435"))]
        if "snapshot_id" in arguments:
            if 'reference_bundle_id' in arguments:
                raise AdapterError('invalid_arguments','Cached snapshot already fixes its temporal reference; capture a new snapshot to select another reference.')
            snap = self.store.get(arguments["snapshot_id"])
            if any(c not in snap["frames"] for c in cameras):
                raise AdapterError("snapshot_camera_missing", "Requested camera was not captured in this snapshot.")
            return snap, cameras
        frames = {}
        for camera in cameras:
            try:
                frames[camera] = self.reader.read(camera)
                if self.state_evidence is not None:
                    self.state_evidence.enrich(frames[camera])
            except AdapterError as error:
                frames[camera] = {"camera_name": camera, "source": "robot_bridge", "revision": None,
                                  "verified": False, "freshness": "unknown", "valid": False,
                                  "status": "failed", "components": {}, "errors": {"transport": error.code},
                                  "image_bytes": None, "depth_bytes": None}
        self.last_read_succeeded = any(f["valid"] for f in frames.values())
        if name == 'get_robot_snapshot' and self.decision_evidence is not None:
            evidence,images=self.decision_evidence.build(frames,arguments.get('reference_bundle_id'))
            return self.store.get(self.store.put(frames,decision_evidence=evidence,evidence_images=images)),cameras
        return self.store.get(self.store.put(frames)), cameras

    def call(self, name, arguments):
        if name=='get_robot_snapshot':arguments={'detail':'decision',**arguments}
        snap, cameras = self._get(name, arguments)
        sid = snap["snapshot_id"]
        public = public_snapshot(snap)
        content = []
        if name == "get_robot_snapshot":
            body = public
            body["requested_cameras"] = cameras
            arrivals = {}
            for camera in cameras:
                parts = snap["frames"][camera].get("components", {})
                for component in ("image", "joint_state", "rgbd_metadata"):
                    stamp = (parts.get(component) or {}).get("received_unix_ns")
                    if type(stamp) is int and stamp > 0:
                        arrivals[camera + "." + component] = stamp
            times = arrivals.values()
            body["association"] = {
                "received_unix_ns": arrivals,
                "observed_span_ms": (max(times)-min(times))/1e6 if len(times)>1 else None,
                "hardware_synchronization_verified": False,
                "meaning": "Host reception only. Missing times unknown. Compare revisions and sensor stamps before fusing."
            }
            body["image_content_order"] = [c for c in cameras if snap["frames"][c].get("image_bytes")]
            for camera in cameras:
                frame = snap["frames"][camera]
                if frame.get("image_bytes"):
                    content.append(types.ImageContent(type="image", mime_type="image/jpeg",
                                                      data=base64.b64encode(frame["image_bytes"]).decode()))
                if frame.get("depth_bytes"):
                    content.append(self._depth_link(sid, camera))
            if snap.get('decision_evidence') is not None:
                labels=['current_'+c+'_rgb' for c in cameras if snap['frames'][c].get('image_bytes')]
                for row in snap.get('_evidence_images',[]):
                    if arguments.get('detail')=='decision':continue
                    content.append(types.ImageContent(type='image',mime_type=row['mime_type'],
                        data=base64.b64encode(row['bytes']).decode()))
                    labels.append(row['label'])
                body['decision_image_order']=labels
                body['decision_evidence']['cache_expired']=snap['cache_expired']
                body['decision_evidence']['cache_age_seconds']=snap['cache_age_seconds']
                body['decision_evidence']['evidence_scope']=snap['evidence_scope']
                body['decision_evidence']['requires_execution_revalidation']=True
            if arguments.get('detail')=='decision':
                report=body.get('decision_evidence',{})
                report.pop('camera_evidence',None)
                report.pop('grasp_specific_guidance',None)  # Full snapshot retains optional grasp instructions; measured jaw evidence stays.
                # Raw RGB-D and all historical evidence stay in SnapshotStore.
                # Decision mode sends only the two current RGB images.
                body['decision_image_order']=body['image_content_order']
                body['response_detail']='decision'
                body['full_snapshot_retained']=True
                body=decision_metadata(body)
            available = [f["valid"] for f in snap["frames"].values()]
            body.update(valid=any(available), status=("complete" if all(f["status"] == "complete"
                        for f in snap["frames"].values()) else "partial" if any(available) else "failed"),
                        source="per_camera_sources", verified=False, freshness="aged" if snap['age_exceeds_advisory_window'] else "unknown")
        else:
            camera = cameras[0]; frame = snap["frames"][camera]; parts = frame["components"]
            body = {"snapshot_id": sid, "camera_name": camera, "source": frame["source"],
                    "revision": frame["revision"], "revision_origin": frame.get("revision_origin"),
                    "verified": False, "freshness": frame["freshness"],
                    "cache_age_seconds": snap["cache_age_seconds"], "cache_expired": snap["cache_expired"],
                    "age_exceeds_advisory_window":snap['age_exceeds_advisory_window'],
                    "evidence_scope":snap['evidence_scope'],"analysis_usable":True,
                    "requires_execution_revalidation":True,
                    "pairing": frame.get("pairing", "unverified"), "errors": deepcopy(frame["errors"])}
            image = parts.get("image", {})
            body["timestamps"] = {k: image.get(k) for k in
                                  ("camera_timestamp_ms", "camera_timestamp_domain", "received_unix_ns")}
            body["camera_serial"] = image.get("camera_serial")
            if name == "get_camera_image":
                body.update(valid=frame.get("image_bytes") is not None, image=deepcopy(image))
                if body["valid"]:
                    content.append(types.ImageContent(type="image", mime_type="image/jpeg",
                                                      data=base64.b64encode(frame["image_bytes"]).decode()))
            elif name == "get_camera_depth":
                rgbd = parts.get("rgbd_metadata", {}); intr = parts.get("intrinsics", {})
                body.update(valid=frame.get("depth_bytes") is not None, encoding="float32_little_endian",
                            unit="m", width=intr.get("width"), height=intr.get("height"),
                            depth_timestamp_ms=rgbd.get("depth_timestamp_ms"),
                            depth_timestamp_domain=rgbd.get("depth_timestamp_domain"),
                            depth_from_color=deepcopy(rgbd.get("depth_from_color")),
                            fully_corrected_color_camera_z=False,
                            interpretation="Original aligned depth samples retained; apply depth_from_color when interpreting color rays.")
                if body["valid"]:
                    link = self._depth_link(sid, camera)
                    body.update(resource_uri=str(link.uri), byte_length=len(frame["depth_bytes"]))
                    content.append(link)
            elif name == "get_camera_intrinsics":
                intr = parts.get("intrinsics")
                body.update(valid=intr is not None, extrinsics_verified=False, extrinsics=None)
                body['calibration_reference'] = deepcopy(frame.get('calibration_reference'))
                if intr is not None:
                    body.update({k: intr[k] for k in ("width", "height", "fx", "fy", "ppx", "ppy")})
                    body.update(distortion_model=intr["model"], distortion_coefficients=deepcopy(intr["coeffs"]))
            elif name == "get_robot_state":
                state = parts.get("joint_state")
                body.update(valid=state is not None, tcp_pose=None, tcp_status="not_provided_or_computed",
                            left_arm=None, gripper=None)
                evidence = frame.get('robot_evidence', {})
                if evidence:
                    body.update(tcp_pose=deepcopy(evidence['tcp_pose']),
                                tcp_status='encoder_FK' if evidence['tcp_pose'] else 'unavailable',
                                gripper=deepcopy(evidence['gripper']),
                                robot_evidence_errors=deepcopy(evidence['errors']))
                if state is not None:
                    body.update(joint_names=state["name"], positions=state["position"],
                                velocities=state.get("velocity") or None, efforts=state.get("effort") or None,
                                ros_stamp_ns=state["stamp_ns"], received_unix_ns=state.get("received_unix_ns"),
                                source_topic=state.get("source_topic"), joint_position_unit="rad")
        return body, content

    @staticmethod
    def _depth_link(sid, camera):
        return types.ResourceLink(type="resource_link", name=f"{camera}-depth-f32le",
                                  uri=f"openarm://snapshots/{sid}/{camera}/depth-f32le",
                                  mime_type="application/octet-stream")

    def read_resource(self, uri):
        match = re.fullmatch(r"openarm://snapshots/([0-9a-f]{32})/(d415|d435)/depth-f32le", uri)
        if not match:
            raise AdapterError("invalid_resource", "Only captured depth resources can be read.")
        sid, camera = match.groups(); snap = self.store.get(sid)
        frame = snap["frames"].get(camera, {})
        if frame.get("depth_bytes") is None:
            raise AdapterError("depth_unavailable", "No depth bytes in this captured frame.")
        return types.ReadResourceResult(contents=[types.BlobResourceContents(
            uri=uri, mime_type="application/octet-stream", blob=base64.b64encode(frame["depth_bytes"]).decode())])
