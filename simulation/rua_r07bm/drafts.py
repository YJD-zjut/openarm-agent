"""Counterfactual parser and *real isolated journal* on existing model calls.

Never create an arm, apply the sibling request, or extend a historical run.
The R06 parser is unchanged. This cannot tell what the next model call would be.
"""
from contextlib import chdir
from copy import deepcopy
import json
import math
from types import SimpleNamespace
from xml.etree import ElementTree as XML

from rua_r05.assets import Assets
from .cross import B, OUT, ROOT, S, ledger, one, rows, sha, save, object_frame


def pad_margin(raw, record):
    # A conservative sampled separation bound on the recorded scans. It does
    # not require assuming rigid alignment of the two pads with the EEF.
    xml = XML.fromstring(raw["actual.xml"])
    radii = [math.hypot(*map(float, g.attrib["size"].split()))
             for g in xml.iter("geom") if g.get("name","").endswith("_pad_collision")
             and g.get("type")=="box"]
    assert len(radii)==2
    scan = rows(raw["evaluation/a11.jsonl"])
    result = []
    for op_id,op in record["physical"]["operations"].items():
        if op["action"] != "close":
            continue
        active = [s for s in scan if s["key"][0]==op_id and not s["terminal"]]
        assert len(active)==op["scans"] and all(len(s["pads"])==2 for s in active)
        # World top support of oriented box minus measured pad centre height.
        margin = min(-object_frame(s,pad)["top_minus_point_mm"] - 1000*max(radii)
                     for s in active for pad in s["pads"])
        result.append(dict(turn=op["turn"], scanned=len(active), opposed=op["opposed_samples"],
                           pad_sphere_clearance_lower_mm=margin))
    return result


def session_at(snap, seen):
    # No robot, no writer. Inherit the existing isolated parser / journal.
    from rua_r06.test_note_batch import session
    s=session()
    s.snapshot=deepcopy(snap)
    s.seen=set(seen)
    return s


def check_case(run,tag,turn,raw,ev,pre,seen):
    from rua_r05.workspace import Session
    from rua_r06.test_pair import Full
    packet=one(json.loads(raw[f"{turn}.response"])["choices"])
    wire=json.loads(raw[f"{turn}.wire"])
    assert sha(raw[f"{turn}.wire"])==pre["wire"]
    expected=[(c["id"],c["function"]["name"],json.loads(c["function"]["arguments"]))
              for c in packet["message"].get("tool_calls",[])]
    before=set(seen)
    assert not before.intersection(c for c,_,_ in expected)
    seen.update(c for c,_,_ in expected)
    if not any(n=="save_asset" for c,n,a in expected):
        return
    views=[json.loads(m["content"][0]["text"])["snapshot"] for m in wire["messages"]
             if m["role"]=="user" and isinstance(m["content"],list)
             and m["content"][0].get("text","").startswith('{"snapshot":')]
    # A standalone draft is legal with only historical images. Do not
    # synthesize a task snapshot from the last published sensor step.
    snap=one(views) if views else None
    snap_id=snap["snapshot_id"] if snap else None
    assert snap is None or any(e["snapshot_id"]==snap_id for e in ev["sample"])
    if len(expected)>1:
        assert snap is not None  # all five mixed packets in this archive
    cid,_,note=one(c for c in expected if c[1]=="save_asset")
    old=session_at(snap,before)
    prior=Full.parse_calls(old,packet,snap,spatial=True)
    candidate=old.parse_calls(packet,snap,spatial=True)
    facts=dict(turn=turn, source=run, sha256=sha(raw[f"{turn}.response"]), snapshot=snap_id,
               note_call=cid, request=[n for _,n,_ in expected],
               rejected_original=len(expected)>1,
               candidate_parser=[n for _,n,_ in candidate])
    if len(expected)==1:
        assert prior==candidate==expected
        saved=one(e for e in ev["asset_result"] if e["call_id"]==cid)["result"]["saved"]
        assert saved["value"]==note["value"] and saved["key"]==note["key"]
        assert saved["provenance"]["snapshot_id"]==snap_id
        return dict(facts, historical_written=saved["revision"], replay=None)
    assert all(k=="invalid_batch" for _,k,_ in prior)
    for ident,_,_ in expected:
        entry=one(e for e in ev["receipt"] if e["call_id"]==ident)
        assert entry["result"]["status"]=="not_started"
        assert entry["result"]["output"]["error"]=="unsafe concurrent actions"
    assert not any(e["call_id"]==cid for e in ev["asset_result"])
    if set(facts["request"])-{"save_asset","preview_move","detail"}:
        assert candidate==prior
        return dict(facts, historical_written=None, replay=None)
    assert candidate==expected
    controls=[]
    for what in ("inflight","unknown","duplicate","no_snapshot","diagnostic","readonly"):
        check=session_at(snap,before)
        if what=="duplicate":
            check.seen.add(cid)
        elif what=="inflight":
            check.log.inflight=True
        elif what=="no_snapshot":
            check.snapshot=None
        else:
            setattr(check,what,True)
        assert all(n=="invalid_batch" for _,n,_ in check.parse_calls(packet,check.snapshot,spatial=True))
        controls.append(what)
    if "detail" in facts["request"]:
        other=dict(snap,snapshot_id="different")
        assert old.parse_calls(packet,other,spatial=True)==prior
        controls.append("other_snapshot")
    # Isolate every replay. A second turn following a hypothetical successful
    # first turn is unobserved; do not replay that future as if it happened.
    branch=OUT/(tag+"-turn"+str(turn))
    branch.mkdir()
    old.arm=SimpleNamespace(run=branch)
    old.source="developer offline parse of "+tag
    events=[]
    old.event=lambda name,**fields:events.append((name,fields))
    saved=Session.actor(old,cid,"save_asset",note)["saved"]
    assert [e[0] for e in events]==["asset_request","asset_result"]
    assert old.seen==before|{cid}
    read=Assets(branch/"task-assets.jsonl").read(note["key"])
    assert read["revisions"]==[1] and read["current"]==saved
    assert saved["authority"]=="historical data only" and saved["value"]==note["value"]
    assert saved["provenance"]["snapshot_id"]==snap_id and saved["provenance"]["call_id"]==cid
    assert saved["provenance"]["run"]!=run
    return dict(facts, historical_written=None, controls=controls,
                replay=dict(written=saved["revision"],authority=saved["authority"],
                            note_hash=sha(json.dumps(note,sort_keys=True).encode()),
                            sibling_dispatched=False))


def main():
    # Same single-process import convention as the original A and H1 replays.
    # Use the frozen r04b_checks/a0-views.json, not a synthetic scene.
    views=ROOT/"R01/a0/views.json"
    assert sha(views.read_bytes())=="b558e8543980686b375878c8df44de4ba07cf452bcdc0eed33ffb644dc474770"
    with chdir(views.parent):
        import rua_r06.test_note_batch  # noqa: F401
    report={}
    for i in range(101,105):
        tag=f"R07S{i}"
        run,raw,manifest,reg,ev,_=ledger(tag,B/tag)
        original=json.loads((OUT.parent/"I01-R07BX1"/(tag+".json")).read_text())
        assert reg["code"]==S and original["archive"]==manifest and original["run"]==run
        cases=[]
        seen=set()
        for pre in ev["preflight"]:
            case=check_case(run,tag,pre["turn"],raw,ev,pre,seen)
            if case:
                cases.append(case)
        margins=pad_margin(raw, original)
        report[tag]=dict(cases=cases, closures=margins)
        print(tag,[(c["turn"],c["request"],c["historical_written"],bool(c["replay"])) for c in cases],
              "lower bounds (mm)",[round(x["pad_sphere_clearance_lower_mm"],3) for x in margins],flush=True)
    save("notes.json",report)


if __name__=="__main__":
    main()
