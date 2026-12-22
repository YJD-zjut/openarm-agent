"""Offline only. Unmodified CLIPSeg on archived camera pixels vs validated geometry."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import cv2
import numpy as np


def load(p):
    return json.loads(p.read_bytes())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def masks(clip, row):
    p=clip/"outputs"/(row["image_sha256"]+".npz")
    assert digest(p)==row["output_sha256"]
    with np.load(p,allow_pickle=False) as f:
        array=np.unpackbits(f["mask_packed"],axis=2).astype(bool)
    assert array.shape==(4,480,640) and row["mask_pixels"]==array.sum((1,2)).tolist()
    # Original segment() mask policy for supplied probability maps.
    components=[]
    selected=[]
    for mask in array:
        _,lab,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8))
        eligible=np.flatnonzero(stats[1:,4]>=20)+1
        chosen=eligible[np.argsort(-stats[eligible,4],kind="stable")[:32]]
        selected.append(np.isin(lab,chosen))
        components.append(len(eligible))
    return np.stack(selected),components


def assess(pred,true):
    intersection=int(np.count_nonzero(pred&true))
    union=int(np.count_nonzero(pred|true))
    return dict(selected=int(pred.sum()),visible=int(true.sum()),intersect=intersection,
                iou=None if not union else intersection/union)


def summary(records):
    def count(cond):
        return sum(bool(cond(r)) for r in records)
    positive=[r for r in records if r["target_red"]]
    negative=[r for r in records if not r["target_red"]]
    return dict(samples=len(records),target_red_state=len(positive),
        target_red_visible=sum(r["visible"]>0 for r in positive),
        target_visible_pixels=count(lambda r:r["visible"]>0),
        anchor_hits_target=count(lambda r:r["anchor_hit"] is True),
        any_red_cube=count(lambda r:r["red_anywhere"]),
        red_when_target_not_red=sum(r["red_anywhere"] for r in negative),
        red_elsewhere_when_target_not_red=sum(r["red_anywhere"] and not r["red_overlap"] for r in negative),
        red_overlap_when_red=sum(r["red_overlap"] for r in positive),
        red_overlap_when_not_red=sum(r["red_overlap"] for r in negative),
        blue_overlap_when_not_red=sum(r["blue_overlap"] for r in negative),
        banana_anywhere=count(lambda r:r["banana_anywhere"]),
        unoccluded_anchor_red_when_red=sum(r["anchor_hit"] is True and r["anchor_red"] for r in positive),
        unoccluded_anchor_when_red=sum(r["anchor_hit"] is True for r in positive),
        unoccluded_anchor_red_when_target_not_red=sum(r["anchor_hit"] is True and r["anchor_red"] for r in negative),
        unoccluded_anchor_when_not_red=sum(r["anchor_hit"] is True for r in negative))


def main(source,clip,geometry):
    out=Path(os.environ["R04_OUTPUT"])
    assert all((p/"exit").read_text().split()[-1]=="0" for p in (source,clip,geometry))
    data=load(clip/"audit.json")
    assert data["input_manifest"]==digest(source/"audit.json")
    assert data["queries"]==["blue cube","red cube","yellow box","banana"]
    assert data["rows_sha256"]==digest(clip/"rows.jsonl")
    inputs=load(source/"audit.json")
    rows=list(map(json.loads,(clip/"rows.jsonl").read_text().splitlines()))
    by={x["image_sha256"]:x for x in rows}
    assert len(by)==len(rows)==data["processed"]
    seen=Counter((item["tag"],item["run"],item["snapshot_id"],item["camera"],row["image_sha256"])
                 for row in rows for item in row["references"])
    assert seen==Counter((k,info["run"],r["snapshot_id"],r["camera"],r["image_sha256"])
                 for k,info in inputs.items() for r in info["frames"])
    assert sum(seen.values())==data["occurrences"]
    historical={}
    for h,r in by.items():
        assert digest(source/"images"/(h+".png"))==h
        # Validate all outputs, including references without geometry.
        pred,counts=masks(clip,r)
        for ref in r["references"]:
            if ref["kind"]=="snapshot":
                historical[ref["snapshot_id"]+ref["camera"]]=dict(
                    ref=ref,eligible_components=counts,selected_pixels=pred.sum((1,2)).tolist(),image_sha256=h)
    answer=dict(coverage=dict(occurrences=sum(seen.values()),unique=len(rows),historical_or_sparse=len(historical)),
        sparse=historical,source=load(clip/"audit.json"),groups={},records={},
        scope="One seeded layout. Offline labels never provided to a policy. Adjacent frames, alternative poses and re-used pixels are not independent trials. Any overlap is weak evidence; inspect IoU and visibility. Absence or raw scores alone do not establish object identity, visibility or model failure.")
    all_rows=[]
    for job,trace in load(geometry/"audit.json")["runs"].items():
        path=geometry/(trace["run"]+".npz")
        assert digest(path)==trace["masks_sha256"]
        with np.load(path,allow_pickle=False) as f:
            truth=np.unpackbits(f["masks"],axis=-1).astype(bool)
        assert len(truth)==len(trace["records"])
        group=[]
        for (target,other),entry in zip(truth,trace["records"],strict=True):
            h=entry["png_sha"]
            assert entry["rgb_sha"]==by[h]["decoded_rgb_sha256"]
            assert seen[(job.split("-")[-1],trace["run"],entry["snapshot"],entry["camera"],h)]==1
            assert int(target.sum())==entry["initial_blue_pixels"] and int(other.sum())==entry["initial_yellow_pixels"]
            pred,counts=masks(clip,by[h])
            rgb=entry["anchor"].get("rgb")
            item=dict(sha=h,revision=entry["revision"],camera=entry["camera"],sim_s=entry["time_s"],
                    target_red=entry["changed"] and entry["affected_geom"]=="block1",
                    other_red=entry["changed"] and entry["affected_geom"]=="block0",
                    visible=int(target.sum()),anchor_hit=entry["anchor_is_initial_blue"],
                    anchor_red=None if rgb is None else rgb[0]>max(rgb[1:]),
                    anchor_mask=None if rgb is None else pred[:,entry["anchor"]["pixel"][1],entry["anchor"]["pixel"][0]].tolist(),
                    blue_overlap=bool((target&pred[0]).any()),red_overlap=bool((target&pred[1]).any()),
                    red_anywhere=bool(pred[1].any()),banana_anywhere=bool(pred[3].any()),eligible_components=counts,
                    target_scores=[assess(v,target) for v in pred],other_scores=[assess(v,other)for v in pred])
            group.append(item)
        all_rows+=group
        answer["records"][job]=group
        answer["groups"][job]={cam:summary([r for r in group if r["camera"]==cam]) for cam in ("d415","d435")}
        print(job,[(cam,s["target_red_visible"],s["red_overlap_when_red"],s["red_when_target_not_red"],s["banana_anywhere"]) for cam,s in answer["groups"][job].items()])
    answer["all_recorded"]=summary(all_rows)
    answer["coverage"]["registered_recorded_frames"]=len(all_rows)
    assert len(all_rows)+len(historical)==data["occurrences"]
    (out/"audit.json").write_text(json.dumps(answer,indent=2,allow_nan=False))
    print(answer["all_recorded"])


if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
