"""Fixed-origin GET reader. No arbitrary URL, proxy, redirect or request body."""
import http.client
import json
import socket
import time

from .contracts import bridge_read_scope
from .errors import AdapterError
from .observation_decode import MAX_RESPONSE, camera_id, decode_observation

HOST, PORT = "127.0.0.1", 18765
ROUTES = frozenset({"/health", "/camera", "/camera/global", "/observation",
                    "/observation/global", "/observation/local_rgbd", "/observation/global_rgbd"})
_SAFE_REMOTE_ERRORS = frozenset({
    "global_rgbd_not_configured", "local_rgbd_not_configured", "joint_state_not_paired_with_color",
    "aligned_depth_or_common_clock_unavailable", "joint_state_missing_or_stale",
    "global_camera_not_configured", "camera_unavailable",
})


class BridgeReader:
    def __init__(self, *, connect_timeout=2.0, read_timeout=3.0, max_response=MAX_RESPONSE):
        if (not 0 < connect_timeout <= 10 or not 0 < read_timeout <= 10
                or type(max_response) is not int or not 0 < max_response <= MAX_RESPONSE):
            raise ValueError("Invalid reader limits")
        self.connect_timeout, self.read_timeout, self.max_response = connect_timeout, read_timeout, max_response

    def get_json(self, route, *, method="GET"):
        if type(route) is not str or method != "GET" or route not in ROUTES:
            raise AdapterError("read_only_boundary", "Only fixed RobotBridge GET routes are permitted.")
        connection = None
        try:
            with bridge_read_scope():
                connection = http.client.HTTPConnection(HOST, PORT, timeout=self.connect_timeout)
                connection.connect()
                connection.sock.settimeout(self.read_timeout)
                wire_socket = connection.sock
                connection.request("GET", route, headers={"Accept": "application/json", "Connection": "close"})
                response = connection.getresponse()
                if 300 <= response.status < 400:
                    raise AdapterError("redirect_denied", "RobotBridge redirects are not permitted.")
                if response.getheader("Content-Encoding", "identity") != "identity":
                    raise AdapterError("invalid_payload", "Unsupported HTTP content encoding.")
                content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip()
                if content_type != "application/json":
                    raise AdapterError("invalid_payload", "Expected JSON from RobotBridge.")
                size = response.getheader("Content-Length")
                if size is not None and (not size.isdecimal() or int(size) > self.max_response):
                    raise AdapterError("response_too_large", "RobotBridge response exceeds the limit.")
                deadline = time.monotonic() + self.read_timeout
                chunks, used = [], 0
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError()
                    if wire_socket.fileno() >= 0:
                        wire_socket.settimeout(remaining)
                    part = response.read1(min(65536, self.max_response + 1 - used))
                    if not part:
                        break
                    chunks.append(part)
                    used += len(part)
                    if used > self.max_response:
                        raise AdapterError("response_too_large", "RobotBridge response exceeds the limit.")
                body = b"".join(chunks)
                if size is not None and len(body) != int(size):
                    raise AdapterError("invalid_payload", "Truncated RobotBridge response.")
                payload = json.loads(body, parse_constant=lambda value: (_ for _ in ()).throw(ValueError()))
                if type(payload) is not dict:
                    raise ValueError()
                if response.status != 200:
                    remote = payload.get("error")
                    code = remote if type(remote) is str and remote in _SAFE_REMOTE_ERRORS else "bridge_http_error"
                    raise AdapterError(code, "RobotBridge could not provide this observation.")
                return payload
        except AdapterError:
            raise
        except (TimeoutError, socket.timeout):
            raise AdapterError("bridge_timeout", "RobotBridge read timed out.") from None
        except (OSError, http.client.HTTPException):
            raise AdapterError("bridge_unavailable", "RobotBridge connection unavailable.") from None
        except (ValueError, UnicodeError, RecursionError):
            raise AdapterError("invalid_payload", "Invalid RobotBridge JSON.") from None
        finally:
            if connection is not None:
                connection.close()

    def read(self, camera):
        camera = camera_id(camera)
        routes = (("/observation/global_rgbd", "/observation/global", "/camera/global") if camera == "d415"
                  else ("/observation/local_rgbd", "/observation", "/camera"))
        attempts = []
        for route in routes:
            try:
                result = decode_observation(self.get_json(route), camera, route=route)
                result["attempts"] = attempts
                return result
            except AdapterError as error:
                attempts.append({"route": route, "error": error.code})
                # Only an explicitly unavailable endpoint permits RGB fallback.
                if error.code not in _SAFE_REMOTE_ERRORS | {"bridge_http_error"}:
                    raise
        raise AdapterError("observation_unavailable", "No observation available from RobotBridge.")
