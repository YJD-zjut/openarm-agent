"""Pure accepted request identity check, usable without simulation dependencies."""

def check_identity(identity, request_id, run_id, endpoint):
    if (identity.get("request_id") != request_id or identity.get("run_id") != run_id
            or not isinstance(identity.get("bridge_id"),str) or not identity["bridge_id"]
            or type(identity.get("worker_pid")) is not int
            or any(identity.get(k) != endpoint[k] for k in ("service_id","gpu","model_revision","worker_pid"))):
        raise ValueError("wrong accepted identity")

