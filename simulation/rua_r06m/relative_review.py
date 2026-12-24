import hashlib,json,sys,math
from pathlib import Path
from relative_placement import relative_placement

root=Path(sys.argv[1])
rows=[]
for turn in range(31,40):
    req=(root/f"{turn+1}.request.json").read_bytes()
    msg=json.loads(req)["messages"][-1]
    response=(root/f"{turn}.response.json").read_bytes()
    calls=json.loads(response)["choices"][0]["message"]["tool_calls"]
    call,=[c for c in calls if c["id"]==msg["tool_call_id"]]
    assert call["function"]["name"]=="check_placement" and msg["role"]=="tool"
    args=json.loads(call["function"]["arguments"])
    source=json.loads(msg["content"])
    before=json.dumps(source)
    result=relative_placement(source)
    assert json.dumps(source)==before
    metrics=result.pop("relative_geometry")
    assert result==source and result["dispatch_authorization"] is None
    g=source["geometry"]
    xy=[args["x_m"],args["y_m"]]
    assert g["requested_xy"]==xy and args["snapshot_id"]==source["snapshot_id"]
    for name,ref in (("tcp","current_tcp"),("shoulder_axis_point","shoulder_axis_point")):
        assert math.isclose(math.dist(g[ref][:2],xy),metrics[f"horizontal_distance_to_{name}_m"])
    if rows:
        assert rows[0]["snapshot"]==source["snapshot_id"] and rows[0]["tcp"]==g["current_tcp"]
    rows.append(dict(turn=turn,xy=xy,snapshot=source["snapshot_id"],tcp=g["current_tcp"],
        relative=metrics,clear=source["nominal_route_found"],request_sha=hashlib.sha256(req).hexdigest(),
        response_sha=hashlib.sha256(response).hexdigest()))
for bad in [dict(source,executed=True),dict(source,error="stale_snapshot"),
            dict(source,geometry=dict(g,frame="tcp")),dict(source,geometry=dict(g,requested_xy=[0,float("nan")]))]:
    assert relative_placement(bad) is bad
for sign in [-1,1]:
    synthetic=dict(source,geometry=dict(g,shoulder_to_wrist_upper_bound=1,high_low_min_wrist_distance=[1+sign*.1,1]))
    out=relative_placement(synthetic)
    assert out["relative_geometry"]["high_low_wrist_bound_margin_m"][0]*sign<0 and out["nominal_route_found"]==source["nominal_route_found"]
summary={}
for name in ("tcp","shoulder_axis_point"):
    distances=[r["relative"][f"horizontal_distance_to_{name}_m"] for r in rows]
    summary[name]=dict(mm=[round(d*1000,1) for d in distances],
                       farther=sum(b>a for a,b in zip(distances,distances[1:])))
print(summary)
Path("frame.json").write_text(json.dumps(dict(run=root.name,summary=summary,rows=rows),indent=2))
