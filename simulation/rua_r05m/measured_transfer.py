"""Developer-only, independent OpenArm measurement control. No policy inference.

One fresh simulation, two original guarded writes at most. Observe what the
existing dual stream and snapshots can actually preserve during a transfer.
No continuation after an incomplete or unknown write. No historical dispatch.
"""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import time

from jsonschema import validate
import numpy as np
from PIL import Image

from backend import put
from rua_r04.history import frame
from rua_r05m.guard_feedback import GuardFeedback


def stamp(sim):
    return (float(sim.d.time),sim.d.qpos.tobytes(),sim.d.qvel.tobytes(),
            sim.d.ctrl.tobytes(),len(sim.ops),sim.snap,sim.locked,sim.planner.allowed,
            sim.planner.payload is not None,sim.planner.support)


def main(condition, pose="native"):
    if condition not in ("change","constant","other") or pose not in ("native","turned"):
        raise ValueError("unregistered variant")
    policy=GuardFeedback(condition)
    cfg,api,task,budget=policy.setup()
    if pose=="turned":
        cfg["q0"]=[0,0,0,1.57,0,0,0,.044,.044]*2
        cfg["q0"][15]=.20
    assert cfg["case"]=="E05-place" and budget is None
    out=Path(os.environ["R04_OUTPUT"])
    sim=policy.sim_class(cfg)
    print("fresh developer simulation",condition,pose,sim.run.name,flush=True)
    policy.started(sim)
    ev=dict(calls=[],observations=[],search=[])
    result=dict(run=sim.run.name,actor="developer measurement control",
                original_user_goal_reference_only=task,condition=condition,pose=pose,
                vlm_requests=0,new_task_score=None,model_delivery=None,model_use=None,
                history_pixels=[],original_guards=True)
    put(out/"registration.json",dict(run=sim.run.name,cfg=cfg,api=api,task=task))
    def call(name,**args):
        start=time.monotonic_ns()
        tools=policy.tools_for(sim,api)
        policy.validate_arguments(sim,name,args,tools)
        schema,=[t["function"]["parameters"] for t in tools if t["function"]["name"]==name]
        validate(args,schema)
        reply=policy.call(sim,name,args,ev)
        images=policy.images_for(sim,name,args,reply)
        end=time.monotonic_ns()
        ev["calls"].append(dict(tool=name,args=args,result=reply,start_ns=start,end_ns=end,
                                 sim_s=float(sim.d.time),image_packets=len(images)))
        if name=="read_watch_images":
            assert len(images)==2*len(args["revisions"])
            for k,rev in enumerate(args["revisions"]):
                raw=base64.b64decode(images[2*k+1]["image_url"]["url"].split(",",1)[1],validate=True)
                obsrow,obs=frame(sim,args["reference"],rev)
                assert np.array_equal(np.asarray(Image.open(io.BytesIO(raw))),obs.rgb)
                result["history_pixels"].append(dict(reference=args["reference"],revision=rev,
                    camera=obsrow["camera"],snapshot_id=obsrow["state_id"],sim_s=obsrow["time_s"],
                    capture_ns=obsrow["captured_ns"],publish_ns=obsrow["published_ns"],
                    request_ns=start,output_ns=end,image_sha256=hashlib.sha256(raw).hexdigest()))
        print(name,round(float(sim.d.time),5),reply.get("status") or reply.get("error") or "",flush=True)
        return reply

    try:
        opened=call("get_robot_snapshot",record_views=["d415","d435"])
        token=opened["recording"]["reference"]
        sid=opened["snapshot_id"]
        result["initial_body"]=call("execution_state")
        result["before_window"]=call("observation_window",start_s=1.,end_s=5.)
        assert not result["before_window"]["frames"]
        item=opened["surfaces"]["d415"][1]
        if item["rgb"][2]>=min(item["rgb"][0:2]):
            raise ValueError("fixture view does not match the developer control")
        call("measure_grasp_axes",snapshot_id=sid,camera="d415",index=1,
             closing_base=[0.,1.,0.],depth_below_top_m=.02)
        preview=call("prepare_grasp_preview",snapshot_id=sid,view="d415",index=1,
                     destination=[.31976126337062283,-.13484354245025762])
        if not preview.get("options"):
            result["end"]="no_candidate"
            return
        grip=call("execute_grasp_attempt",preview_id=preview["options"][0]["preview_id"],after_operation=0)
        if grip.get("status")!="completed" or sim.locked:
            result["end"]="grasp_interrupted"
            return
        result["grasp_body"]=call("execution_state")
        before=stamp(sim)
        query=call("observation_window",start_s=1.,end_s=5.)
        result["window_after_grasp"]=query
        for name in ["d415","d435"]:
            selected=[r["revision"] for r in query["frames"] if r["kind"]=="recorded_view"
                      and r["reference"]==token and r["camera"]==name]
            if selected:
                call("read_watch_images",reference=token,revisions=selected)
        assert stamp(sim)==before
        assert all(r["capture_ns"]<=r["publish_ns"]<=r["request_ns"]<=r["output_ns"] for r in result["history_pixels"])
        # Negative read of previous currency. No stale physical call.
        try:sim.current(sid)
        except ValueError as err:result["old_reference_rejected"]=str(err)
        else:raise AssertionError("stale action privilege")
        held=call("get_robot_snapshot")
        if not held.get("snapshot_id"):
            result["end"]="no_followup_observation"
            return
        placed=call("place_on_support",x_m=.30,y_m=-.09,snapshot_id=held["snapshot_id"],after_operation=1)
        if placed.get("status")!="completed" or sim.locked:
            result["end"]="place_interrupted"
            return
        result["release_body"]=call("execution_state")
        call("get_robot_snapshot")
        result["end"]="guarded_calls_completed"
    finally:
        result.update(locked=sim.locked,record_count=0 if sim.stream is None else len(sim.stream.log),
                      operation_count=len(sim.ops),sim_s=float(sim.d.time),
                      physical_effect="separate offline evaluation required",
                      scope="Existing body API outputs and pixel decoding only. No model, no autonomous decision or success attribution.")
        put(sim.run/"developer_calls.json",ev)
        put(out/"audit.json",result)
        sim.close()


if __name__=="__main__":
    main(*sys.argv[1:])
