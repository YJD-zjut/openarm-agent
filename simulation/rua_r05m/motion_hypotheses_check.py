"""Archived OpenArm record controls. No simulator or policy inference."""
import copy
from hashlib import sha256
import json
from pathlib import Path
import os
import sys
from types import SimpleNamespace
from jsonschema import validate
from rua_r05m.transfer_review import load_stream
from rua_r05m.motion_hypotheses import MotionEvidence
from rua_r05m.guard_feedback import GuardFeedback


def main(p):
    s,ref=load_stream(p)
    policy=MotionEvidence("change")
    baseline=GuardFeedback("change")
    original=baseline.setup()
    revised=policy.setup()
    assert original[0]==revised[0] and original[2:]==revised[2:] and policy.system==baseline.system
    assert revised[1][:-1]==original[1]
    name="recorded_motion_hypotheses"
    assert revised[1][-1]["function"]["name"]==name and name not in policy.writes
    logs=s.subscriptions[ref].log
    before=copy.deepcopy(logs)
    s.ops=[]
    s.snap=None
    api=policy.tools_for(s,revised[1])
    args=dict(reference=ref,start_revision=1,through_revision=4,
              center_base_m=[.31,-.12,.35],radius_m=.05)
    schema,=[t["function"]["parameters"]for t in api if t["function"]["name"]==name]
    validate(args,schema)
    policy.validate_arguments(s,name,args,api)
    result=policy.call(s,name,args,None)
    assert not result["executed"] and not result["action_snapshot"] and result["physical_identity"] is None
    assert [r["revisions"] for r in result["rows"]]==[[1,2],[3,4]]
    result["rows"][0]["contacts"]["left"]=True
    result["rows"][0]["cameras"].clear()
    assert logs==before
    checks=[]
    def reject(label,**update):
        r=policy.call(s,name,dict(args,**update),None)
        assert r["dispatched"] is False and r["dispatch_authorization"] is None
        checks.append([label,r["error"]])
    reject("unknown recording",reference="unrelated")
    reject("after last revision",through_revision=len(logs)+1)
    reject("reversed",start_revision=3,through_revision=1)
    reject("bool",start_revision=True)
    reject("unknown numerical value",radius_m=float("nan"))
    reject("zero extent",radius_m=0)
    reject("invalid dimensions",center_base_m=[.4])
    reject("unexpected authority",execute=True)
    for k,bad in [("run","other"),("revision",1),("state_id","other"),("evidence","wrong"),
                  ("calibration_sha256","wrong"),("contacts",{"left":True,"right":True}),
                  ("quat_xyzw",[1,0,0,0]),("slides_m",[0,0]),("time_s",1.1)]:
        saved=logs[1][k]
        assert bad!=saved
        logs[1][k]=bad
        reject(k)
        logs[1][k]=saved
    assert logs==before and not s.ops and s.snap is None
    out=dict(run=p.name,original_cfg_system_tools_task_budget=True,negative=checks,
             measurements_unchanged=True,claims=["actual archive/new tool read", "one state per synchronous camera pair"],
             limitations=["synthetic body counterexamples","not autonomous or default","no proof of live post-write usability"],
             input_sha256=sha256((p/"stream.jsonl").read_bytes()).hexdigest())
    Path(os.environ["R04_OUTPUT"],"audit.json").write_text(json.dumps(out,indent=2))
    print("paired camera read",len(checks),"refusals, original task/guards/records retained")


if __name__=="__main__":
    main(Path(sys.argv[1]))
