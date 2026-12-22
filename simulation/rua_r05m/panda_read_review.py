"""Offline review. No model, controller, token counter or physical simulator."""
import copy
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from rua_r05m.handoff_review import decode, one

ORIGINAL = "25d4b91a05c67ddc76a481a926a63f0eff3119ff"
CHECK = "ff2b8db29245f6cf12adb63377464a6e48fd492f"
SOURCE = {}


def load(repo, rev, path):
    data = subprocess.check_output(["git", "-C", repo, "show", rev + ":simulation/" + path])
    SOURCE[rev + ":" + path] = sha256(data).hexdigest()
    m = ModuleType("reviewed_" + path)
    exec(compile(data, path, "exec"), m.__dict__)
    return m


def test_order(old, new, events):
    result = {}
    for name, ix in [("ordered", [0,1,3,2,4]), ("late", [0,1,2,3,4]),
                     ("missing", [0,1,2,4]), ("subsequent_task", [0,1,3,2,0,4]),
                     ("out_of_order", [0,3,1,2,4]), ("repeat_result", [0,1,3,3,2,4])]:
        r = [events[i] for i in ix]
        result[name] = []
        for module in (old, new):
            try:
                v = module.inspect(r)
                assert v["task_success"] is None and v["process_exit"] is None
                result[name].append(v["interaction_complete"])
            except ValueError:
                result[name].append("rejected")
    assert result["late"] == [True, False]
    assert [v[-1] for v in result.values()] == [True, False, False, False, "rejected", "rejected"]
    return result


def test_reader(reader):
    def actor():
        # Isolate the historical branch. The parent actor cannot dispatch.
        s = object.__new__(reader.Kept)
        s.source, s.diagnostic, s.variant, s.seen, s.unknown = "self", False, "conditional", set(), False
        s.log = SimpleNamespace(inflight=False, obs="obs", decide=lambda *a: None)
        s.current = lambda: {"id":"state"}
        s.feedback = lambda cid, r: r
        return s
    def record(key, ident, seq):
        p = Path("r02_evidence/E") / key / (ident + ".jsonl")
        p.parent.mkdir(parents=True, exist_ok=True)
        receipt = dict(kind="receipt",result=dict(execution=ident+"/"+str(seq),status="completed",
                       reason=None,body=dict(gap_m=.04,contact_checks=["observed"])))
        p.write_text(json.dumps(receipt)+"\n")
        return p
    results = {}
    def call(tag):
        s = actor()
        try:
            r = s.actor("c", "closure_history", {})
            results[tag] = r
        except Exception as exc:
            results[tag] = dict(raised=type(exc).__name__)
        assert not s.unknown and s.seen == {"c"} and not s.log.inflight
        try:
            s.actor("c","closure_history",{})
        except RuntimeError:
            return
        raise AssertionError("reused cid")
    cwd = Path.cwd()
    with tempfile.TemporaryDirectory() as temp:
        try:
            os.chdir(temp)
            call("absent")
            record("base4102", "a"*32, 64)
            p = record("read4102", "b"*32, 111)
            ok = p.read_text()
            call("valid_fixture")
            for key, v in (("duplicate",ok+ok),("syntax","{"),("null","null\n"),("list","[]\n"),
                           ("missing_key","{}"),("null_receipt",'{"kind":"receipt","result":null}')):
                p.write_text(v)
                call(key)
            for flag in ("unknown","inflight"):
                s = actor()
                setattr(s if flag=="unknown" else s.log,flag,True)
                try:
                    s.actor("c","closure_history",{})
                except RuntimeError:
                    results[flag] = "blocked"
                assert not s.seen
        finally:
            os.chdir(cwd)
    assert results["valid_fixture"]["status"] == "read"
    for k in ("absent","duplicate","syntax","missing_key"):
        assert results[k]["status"]=="not_started" and results[k]["dispatched"] is False
    return results


def audit_run(files, old, new, sheet, legacy):
    ledger = list(map(json.loads,files[one(k for k in files if k.endswith(".jsonl") and "/" not in k and len(k)==38)].splitlines()))
    follow = one(e for e in ledger if e["kind"] == "research_followup")
    task = one(e for e in ledger if e["kind"] == "current_user_task")
    first = one(e for e in ledger if e["kind"]=="r05_config")
    wire_count = sum(name.endswith(".wire") for name in files)
    counts = Counter()
    samples = {}
    for i in range(1,wire_count+1):
        q = json.loads(files[f"{i}.wire"])
        ms = q["messages"]
        current = task if i<=follow["after_turn"] else follow
        direct, wrapped = False, False
        for m in ms:
            if m["role"]!="user" or type(m["content"]) is not str:
                continue
            t=m["content"]
            direct |= t==current["task"]
            if t.startswith("Current user task event "):
                e=json.loads(t.removeprefix("Current user task event "))
                wrapped |= e.get("task")==current["task"] and e.get("event_id")==current["id"]
        counts["wrapped_correct"]+=int(wrapped)
        counts["plain"]+=int(direct)
        counts["no_exact_or_matched_wrapper"]+=int(not (wrapped or direct))
        head=ms[2]["content"] if len(ms)>2 and ms[2]["role"]=="user" else ""
        if type(head) is str and head.startswith("Historical"):
            counts[head.split(".")[0]]+=1
        calls={c["id"]:c for m in ms if m["role"]=="assistant" for c in m.get("tool_calls") or []
               if c["function"]["name"]=="surface_point"}
        for m in ms:
            if m["role"]!="tool" or m["tool_call_id"] not in calls:
                continue
            cid=m["tool_call_id"]
            v=json.loads(m["content"])
            if type(v)!=dict or v.get("status")!="read" or "query" not in v or cid in samples:
                continue
            event = calls[cid]
            query=v["query"]
            if json.loads(event["function"]["arguments"])!=query:
                continue
            # Real paired call and reply. Controlled omission from a copy, not a claim
            # that the historical turn would itself be eligible for reprojection.
            h=[dict(role="assistant",tool_calls=[event]),m]
            s=dict(snapshot_id=query["snapshot_id"],state_id=v["state_id"])
            cases={}
            for stage in ("Historical directory only.","Historical references (not active instructions)."):
                bare=dict(messages=[ms[0],ms[1],dict(role="user",content=stage)])
                p=sheet.project(bare,h,s)
                row=json.loads(p["messages"][2]["content"].splitlines()[-1])["rows"][0]
                assert row==[1,query["camera"],query["x"],query["y"],*[v[k] for k in
                       ("measured_sim_s","world_m","valid_3x3","edge_or_missing","depth_span_m","quality")]]
                assert sheet.project(bare,h,dict(s,state_id="wrong")) is bare
                assert sheet.project(bare,h,dict(s,snapshot_id="wrong")) is bare
                present=dict(messages=bare["messages"]+h)
                assert sheet.project(present,h,s) is present
                wrong=copy.deepcopy(h)
                wrong[0]["tool_calls"][0]["function"]["arguments"]=json.dumps(dict(query,x=query["x"]+1))
                assert sheet.project(bare,wrong,s) is bare
                cases[stage]=[legacy.project(bare,h,s) is not bare,p is not bare]
            samples[cid]=dict(turn=i,wire=sha256(files[f"{i}.wire"]).hexdigest(),cases=cases)
    return dict(tag=first["tag"],n=wire_count,task_counts=dict(counts),
                closure=[m.inspect(ledger) for m in (old,new)],point_fixtures=samples)


def main(repo, package, expected, counterexample):
    with patch.dict(sys.modules, r03b=SimpleNamespace(Bound=object,tool=None,autonomous=None,run=None)):
        reader = load(repo,ORIGINAL,"r03b_keep.py")
    old=load(repo,ORIGINAL,"rua_r05/closure_status.py")
    new=load(repo,CHECK,"rua_r05/closure_status.py")
    sheet=load(repo,ORIGINAL,"rua_r05/point_sheet.py")
    legacy=load(repo,"29b8ab976e24fd7dac3731e090f6765ce079d0a3","rua_r05/point_sheet.py")
    result=dict(source=SOURCE,ordering=test_order(old,new,json.loads(Path(counterexample).read_bytes())["events"]),
                closure_history=test_reader(reader),runs={},model_calls=0,physics_steps=0,
                scope="Source functions and recorded messages; synthetic compression, archive faults and actor parent. No generation, new integration, token fitting, live receipt delivery or behavior benefit.")
    for name, files, omitted in decode(Path(package),expected):
        item=audit_run(files,old,new,sheet,legacy)
        result["runs"][name]=item
        print(item["tag"],item["n"],item["task_counts"],len(item["point_fixtures"]),flush=True)
    assert len(result["runs"])==2
    (Path(os.environ["R04_OUTPUT"])/"audit.json").write_text(json.dumps(result,indent=2))


if __name__=="__main__":
    main(*sys.argv[1:])
