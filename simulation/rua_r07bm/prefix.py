"""Test Scientist's adjacent-change comparison at the actual read opportunity.

Use already recorded exposures. Neither the intervention nor downstream
responses can select an image. Score first, then compare with the logged event,
the actor-visible subset and the independent archived report. No new rollout.
"""
from io import BytesIO
import json
from pathlib import Path

import numpy as np

from rua_perception.observation import Identity, Observation
from rua_r06m.openarm_feed import OpenArmFeed
from rua_r07m.panda import read_subset
from .changes import contrast
from .cross import B, ROOT, OUT, save, sha


def score(exposures):
    # Sequential inputs, no retrospective replacement of a prior result.
    first = previous = prior_id = None
    anchor = pair = None
    scores = []
    for idx, obs in exposures:
        if previous is None:
            first = previous = obs
        a = contrast(first, obs)[0]["mean_change"]
        b = contrast(previous, obs)[0]["mean_change"]
        if a is not None and (anchor is None or a > anchor[0]):
            anchor = (a, idx)
        if prior_id is not None and b is not None and (pair is None or b > pair[0]):
            pair = (b, prior_id, idx)
        scores.append(dict(key=idx, time_s=obs.identity.time_s, first=a, adjacent=b,
                           from_first=anchor[1] if anchor else None,
                           bracket=list(pair[1:]) if pair else None))
        previous,prior_id = obs,idx
    return scores


def panda(tag):
    raw=read_subset(B/tag)
    run,files,meta=raw
    record=json.loads((OUT.parent/"I01-R07BX1"/(tag+".json")).read_bytes())
    assert record["archive"]==meta and record["run"]==run
    frames=record["frames"]
    h=record["handoff"]
    turn=h["next_request"]
    accepted=record["requests"][str(turn)]["preflight_ns"]
    ids=sorted(map(int,frames))
    publications=[i for i in ids if frames[str(i)]["publish_ns"]<=accepted]
    assert publications==ids[:len(publications)]
    seen=[i for i in ids if turn in frames[str(i)]["main_turns"]]
    assert max(seen)==h["delivered"] and set(seen)<=set(publications)

    def images(cam):
        for i in ids:
            raw=files[run+"/r05-frame-"+str(i)+".npz"]
            sid=run+"/"+str(i)+"/"+sha(raw)
            assert "sha256:"+sha(raw)==frames[str(i)]["evidence"]
            with np.load(BytesIO(raw),allow_pickle=False) as z:
                t=float(z["time"])
                identity=Identity(sid,sid,cam,t,"world","archived Panda RGB-D")
                yield i,Observation(identity,z[cam],z[cam+"_z"],z[cam+"_K"],z[cam+"_T"],
                                    dict(state_id=sid,time_s=t))

    cameras={}
    for cam in ("agentview","robot0_eye_in_hand"):
        scores=score(images(cam))
        at=scores[len(publications)-1]
        cameras[cam]=dict(all_prefixes=scores, at_request=at, full=scores[-1],
            selected_actually_visible=[k for k in at["bracket"] if k in seen])
    report=(ROOT/"R07B-3a783e38"/(tag+".json")).read_bytes()
    reference=json.loads(report)
    for cam,result in cameras.items():
        ref=reference[cam]
        s=result["full"]
        ordered=[[e[k] for k in ("key","first","adjacent")] for e in result["all_prefixes"]]
        assert [v[0] for v in ordered]==[v[0] for v in ref["scores"]]
        result.update(compare_full_order=(ref["from_first"],ref["adjacent"])==(s["from_first"],s["bracket"][1]),
                      max_abs_score_delta=float(np.max(np.abs(np.subtract(ordered,ref["scores"])))))
    print(tag,len(ids),"first new",h["first_published"],"available to",publications[-1],
          "motion frames in that wire",seen,[(s["at_request"]["bracket"],s["full"]["bracket"],
          s["compare_full_order"],s["max_abs_score_delta"]) for s in cameras.values()],flush=True)
    return dict(run=run,archive=meta,index_sha256=sha(report),turn=turn,wire=record["requests"][str(turn)]["wire"],
        cutoff=accepted,published=publications,received=seen,first_new=h["first_published"],cameras=cameras)


def arm(row):
    run=Path("runs")/row["run"]
    ref=json.loads((run/"stream.jsonl").read_bytes().splitlines()[0])["reference"]
    watermark=row["receipt"]["latest_publication_ns"]
    data=[]
    def emit(k,**kw):
        if k=="queued":
            data.append(kw["source"])
    feed=OpenArmFeed(run,ref,("d415",),emit)
    with (run/"stream.jsonl").open("rb") as f:
        for line in f:
            entry=json.loads(line)
            if entry["published_ns"]>watermark:
                break
            feed.add(entry)
    feed.finish_publications()
    assert data[-1]["views"]["d415"]["published_ns"]==watermark
    scores=score((p["step"],feed.observation(p,"d415")) for p in data)
    pick=scores[-1]
    chosen=row["receipt"]["selected_revision"]
    # Only now join the independent material log. A mark does not prove
    # visibility in a camera or object identity in a mask.
    marks=row["material_records"]
    def changed(t):
        flips=[m for m in marks if m["t"]<=t]
        if not flips:
            return False
        return flips[-1]["after"]!=marks[0]["before"]
    by_id={x["key"]:x for x in scores}
    timing=[changed(by_id[k]["time_s"]) for k in pick["bracket"]]
    print(row["job"],"bracket",pick["bracket"],"material changed",timing,
          "anchor",pick["from_first"],"returned",chosen,flush=True)
    return dict(run=row["run"],reader_before=watermark,rank=scores,actual_selected=chosen,
                changed_at_pair=timing,condition=row["spec"],matches_intervention=row["intervention_matched"])


if __name__=="__main__":
    p={"R07S"+str(i):panda("R07S"+str(i)) for i in range(101,105)}
    save("panda.json",p)
    cases=json.loads((OUT.parent/"I01-R07BE6"/"samples.json").read_bytes())
    save("arm.json",{name:arm(record) for name,record in cases.items()})
