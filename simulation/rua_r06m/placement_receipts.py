"""Reconcile delivered placement feedback with subsequent choices; no replay."""
import hashlib
import json
from pathlib import Path
import sys


def read_trace(root):
    for path in sorted(root.glob("*.response.json"), key=lambda p: int(p.name.split(".")[0])):
        turn = int(path.name.split(".")[0])
        response = json.loads(path.read_bytes())
        for choice in response.get("choices") or []:
            for call in choice["message"].get("tool_calls") or []:
                tool = call["function"]
                if tool["name"] not in ("place_on_support", "get_robot_snapshot", "check_placement", "placement_probes", "compare_placements"):
                    continue
                req = root / f"{turn+1}.request.json"
                row = dict(turn=turn, tool=tool["name"], response_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                           call_id=call["id"], arguments=tool["arguments"], next_input_match=False)
                if req.exists():
                    messages = json.loads(req.read_bytes())["messages"]
                    matches = [m for m in messages if m.get("role") == "tool" and m.get("tool_call_id") == call["id"]]
                    if len(matches) > 1:
                        raise ValueError("ambiguous feedback identity")
                    if matches and matches[0].get("name", tool["name"]) != tool["name"]:
                        raise ValueError("ambiguous feedback identity")
                    if matches:
                        value = json.loads(matches[0]["content"])
                        guard = value.get("execution_guard_state") or {}
                        body = value.get("body") or {}
                        row.update(next_input_match=True, request_sha256=hashlib.sha256(req.read_bytes()).hexdigest(),
                                   guard_op=guard.get("operation_number"), guard_time=guard.get("sim_s"),
                                   guard_observation=guard.get("observation"),
                                   tcp_equal=(body["start_tcp"] == body["end_tcp"] if body.get("start_tcp") and body.get("end_tcp") else None))
                        if tool["name"] in ("check_placement", "placement_probes"):
                            row["tool_content_bytes"] = len(matches[0]["content"].encode())
                            row["sim_s"] = value.get("sim_s")
                            row["probes"] = []
                            for probe in (value.get("rows") or [value]):
                                geo = probe.get("geometry") or {}
                                checks = probe.get("checks") or []
                                row["probes"].append(dict(
                                    xy=probe.get("base_xy_m", geo.get("requested_xy")),
                                    nominal_clear=probe.get("nominal_clear", probe.get("nominal_route_found")),
                                    error=probe.get("error"),
                                    stages=[c.get("result") for c in checks],
                                    pairs=[c["first_predicted_pair"] for c in checks if "first_predicted_pair" in c]))
                        for key in ("operation_number","snapshot_id","refresh_required","status","error","reason",
                                    "partial","dispatched","actual_base","transport_search","observation_before"):
                            if key in value:
                                row[key] = value[key]
                yield row


if __name__ == "__main__":
    root = Path(sys.argv[1])
    print(json.dumps(dict(run=root.name, rows=list(read_trace(root)),
                          scope="Client inputs only. Endpoint equality does not establish path, physical rest or permission."), indent=2))

