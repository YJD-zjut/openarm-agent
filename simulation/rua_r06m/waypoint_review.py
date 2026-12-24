"""Check placement feedback against witnessed target transforms, without dispatch."""
import hashlib
import json
import math
from pathlib import Path
import sys


def evaluate(geometry, tcp):
    if geometry["frame"] != "base" or geometry["units"] != "m":
        raise ValueError("unexpected coordinate convention")
    x, y = geometry["requested_xy"]
    sx, sy, sz = geometry["shoulder_axis_point"]
    off = geometry["wrist_axis_point_in_tcp"]
    bound = geometry["shoulder_to_wrist_upper_bound"]
    if not all(math.isfinite(v) for v in (x,y,sx,sy,sz,*off,bound)) or bound <= 0:
        raise ValueError("invalid chain")
    # Base-Z yaw rotates this vector around the fixed target TCP.
    dx,dy,dz = [sum(v*w for v,w in zip(row[:3],off)) for row in tcp[:3]]
    horizontal = abs(math.hypot(x-sx,y-sy)-math.hypot(dx,dy))
    out = {}
    for name,z,d in zip(("carry","lower"),geometry["high_low_tcp_z"],
                        geometry["high_low_min_wrist_distance"],strict=True):
        minimum = math.hypot(horizontal,z+dz-sz)
        if not math.isclose(minimum,d,rel_tol=1e-9,abs_tol=1e-10):
            raise ValueError("reported bound mismatch")
        out[name] = dict(minimum_m=minimum, upper_m=bound,
                         slack_mm=1000*(bound-minimum),
                         exact_target_exceeds_bound=minimum > bound)
    return out


def review(root):
    rows=[]
    for f in sorted(root.glob("*.request.json"),key=lambda f:int(f.name.split(".")[0])):
        turn=int(f.name.split(".")[0])
        if turn==0:
            continue
        messages=json.loads(f.read_bytes())["messages"]
        for m in messages:
            if m.get("role")!="tool" or not m.get("tool_call_id","").startswith(f"native_{turn-1}_"):
                continue
            if not isinstance(m["content"],str) or "bounded_transport_search_failed" not in m["content"]:
                continue
            r=json.loads(m["content"])
            if r.get("reason")!="bounded_transport_search_failed":
                continue
            g=r["placement_geometry"]
            op=r["operation_number"]
            log=root/f"transport-{op}.json"
            checks=json.loads(log.read_bytes())
            counts={}
            for check in checks:
                k=check["result"]
                counts[k]=counts.get(k,0)+1
            assert counts==r["transport_search"]["first_failed_check_counts"]
            assert g["requested_xy"]==[r["intent"]["x_m"],r["intent"]["y_m"]]
            rows.append(dict(next_turn=turn,op=op,xy=g["requested_xy"],first_rejections=counts,
                             request_sha=hashlib.sha256(f.read_bytes()).hexdigest(),
                             checks_sha=hashlib.sha256(log.read_bytes()).hexdigest(),
                             bounds=evaluate(g,r["body"]["start_tcp"])))
    return dict(run=root.name,rows=rows,scope="Exact nominal targets, free base yaw only. Positive slack is not a solution. Lower bound analysis is not an executed check; no claim about tolerance, other orientations, collision, or global reach.")


if __name__=="__main__":
    result=review(Path(sys.argv[1]))
    if not result["rows"]:
        raise ValueError("no matching placement feedback")
    print(json.dumps(result,indent=2,allow_nan=False))

