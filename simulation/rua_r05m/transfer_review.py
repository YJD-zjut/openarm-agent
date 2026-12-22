"""Offline only. Compare optical controls, physical evidence and sampled kinematics."""
import gzip
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

import numpy as np
from evaluate import evaluate
from model import axes
from rua_r04.history import frame
from rua_r04b.anchor import at
from rua_r05m.motion_hypotheses import body_samples, hypotheses
from rua_e.tasks import task


def read(f):
    return json.loads(f.read_bytes())


def load_stream(p):
    groups={}
    for e in map(json.loads,(p/"stream.jsonl").read_text().splitlines()):
        groups.setdefault(e["reference"],SimpleNamespace(log=[])).log.append(e)
    reference,=groups
    return SimpleNamespace(run=p,subscriptions=groups,stream_dir=p/"stream"),reference


def initial(p):
    ev=read(p/"developer_calls.json")
    return [e["result"] for e in ev["calls"] if e["tool"]=="get_robot_snapshot"]


def center(item):
    # Original visible box/surface assumption from general09, not the actual size.
    return np.array(item["top"])-axes[:,2]*item["height"]/2


def candidates(p, out):
    """No labels/timeline/ground truth read here. Reuse previously returned hypotheses."""
    s,ref=load_stream(p)
    n=len(s.subscriptions[ref].log)
    states=body_samples(s,ref,1,n)
    picks=initial(p)[0]["surfaces"]["d415"]
    by_index={}
    for j,v in enumerate(picks):
        radius=math.hypot(*v["span"],v["height"])/2
        loc=center(v).tolist()
        by_index[j]=dict(initial_patch=v,radius=radius,
                series=hypotheses(states,loc,radius),
                sensitivity={str(factor):hypotheses(states,loc,factor*radius)["rows"][-1]["hypotheses_base_m"]["contact_and_proximity"]
                             for factor in (.5,2.,10.)})
    (out/"predictions.json").write_text(json.dumps(by_index,allow_nan=False))
    return by_index


def optical(p,audit):
    snaps=initial(p)
    # Both seeds from first returns. No event mask supplied.
    s,ref=load_stream(p)
    seeds=snaps[0]["surfaces"]["d415"]
    rows=[]
    for r in audit["history_pixels"]:
        e,o=frame(s,ref,r["revision"])
        assert (r["reference"],r["snapshot_id"],r["camera"],r["sim_s"])==(
            ref,e["state_id"],e["camera"],e["time_s"])
        rows.append(dict(**r, archive_sha=e["evidence"],
                 anchor_projections=[at(o,np.asarray(item["top"])) for item in seeds]))
    return rows


def physical(p, out, cfg, audit):
    # Evaluate on copies: evaluate.py writes evaluation.json beside its inputs.
    dest=out/"grade"
    dest.mkdir()
    for name in ("physics.npz","config.json","layout.json","operations.json","contacts.json","stages.json"):
        shutil.copyfile(p/name,dest/name)
    strict=evaluate(dest)
    layout=read(p/"layout.json")
    with np.load(p/"physics.npz",allow_pickle=False) as d:
        times=d["time"]
        positions=d["qpos"]
    assert strict["requests"]==0 and abs(times[-1]-audit["sim_s"])<=.0100001
    contacts=read(p/"contacts.json")
    assert len(times)==len(positions)==len(contacts)
    held={}
    for target,addr in layout.items():
        pos=positions[:,addr:addr+3]
        both=[]
        supported=[]
        for pairs in contacts:
            others={a if b==target else b for a,b in pairs if target in (a,b)}
            both.append("front_table" not in others and all(
                    f"openarm_right_{side}_finger_collision" in others for side in ("left","right")))
            supported.append(others=={"front_table"})
        k=len(supported)
        while k and supported[k-1]:
            k-=1
        i=int(np.argmin(abs(times-.45)))
        rise=pos[:,2]-pos[i,2]
        held[target]=dict(first_sim_s=float(times[i]),last_sim_s=float(times[-1]),
              opposed_without_table_samples=sum(both),
              max_rise_with_opposed_no_table_m=float(max(rise[both])) if any(both) else None,
              net_m=(pos[-1]-pos[i]).tolist(),only_table_tail_samples=len(supported)-k,
              supported_span_s=float(times[-1]-times[k]) if k<len(times) else None)
    # The evaluator's red-only aggregate remains intact.
    return dict(identity=p.name,grade_copy=dest.name,original_aggregate_red_placed=strict["placed"],
                strict_by_object=strict["objects"],sampled=held,actuator_receipts=strict["receipts"],
                scope="Control trace at 10 ms, cached contact pairs follow the pre-integration solve. Post-state positions and sampled contacts are distinct. No score-followup steps.")


def truth(p):
    # Offline observation matching at the pre-integrate timestamp, not future labels.
    grouped={}
    with gzip.open(p/"solve.jsonl.gz","rt") as f:
        for line in f:
            t=json.loads(line)
            assert t["run"]==p.name
            key=(t["target"],round(1000*t["solve_s"]))
            assert key not in grouped
            grouped[key]=(t["solve_s"],t["xyz_m"],t["stage"])
    return grouped


def residuals(p, pred):
    gt=truth(p)
    snapshots=initial(p)
    results={}
    # Evaluation only. Color and patch identity conventions specific to this visible fixture.
    for j,name,tag in ((1,"block0","yellow"),(0,"block1","blue")):
        item=pred[j]
        rgb=item["initial_patch"]["rgb"]
        assert (max(rgb[:2])<rgb[2])==(tag=="blue")
        samples=[]
        for sample in item["series"]["rows"]:
            t=sample["sim_s"]
            point=gt.get((name,round(1000*t)))
            if point is None:
                samples.append(dict(t=t,status="no solve at exact time"))
                continue
            time,xyz,stage=point
            assert abs(time-t)<1e-8
            errors={k:math.dist(pt,xyz) for k,pt in sample["hypotheses_base_m"].items()}
            samples.append(dict(t=t,stage=stage,xyz=xyz,errors_m=errors,bilateral=sample["bilateral"]))
        matched=[r for r in samples if "errors_m" in r]
        def subset(rows):
            if not rows:return None
            return dict(n=len(rows),mean_abs_m={k:float(np.mean([r["errors_m"][k] for r in rows]))
                    for k in rows[0]["errors_m"]},last_m=rows[-1]["errors_m"])
        final=snapshots[-1]["surfaces"]["d415"]
        # Direct vision baseline, without selecting closest by evaluation error.
        fresh=[v for v in final if (v["rgb"][2]>max(v["rgb"][:2]))==(tag=="blue")]
        last=item["series"]["rows"][-1]
        # The post-integration last time has no subsequent solve. Keep it separate.
        with np.load(p/"physics.npz",allow_pickle=False) as data:
            addr=read(p/"layout.json")[name]
            xyz=data["qpos"][-1,addr:addr+3].tolist()
            lag=float(last["sim_s"]-data["time"][-1])
        results[name]=dict(samples=samples,matched=subset(matched),
            contacts=subset([r for r in matched if r["bilateral"]]),
            transfer=subset([r for r in matched if r["stage"] in ("lift","carry","lower")]),
            release_and_withdraw=subset([r for r in matched if r["stage"].startswith(("release","withdraw"))]),
            final_nearest_previous=dict(lag_s=lag,xyz=xyz,
                fresh_color_matching_returned_candidates=len(fresh),
                direct_fresh_estimate_m=center(fresh[0]).tolist() if len(fresh)==1 else None,
                direct_fresh_error_m=math.dist(center(fresh[0]),xyz) if len(fresh)==1 else None,
                prior_errors_m={k:math.dist(v,xyz) for k,v in last["hypotheses_base_m"].items()},
                sensitivity_m={k:math.dist(v,xyz) for k,v in item["sensitivity"].items()}))
    return results


def main(jobs):
    base=Path(os.environ["R04_OUTPUT"])
    results={}
    for job in jobs:
        j=Path(job)
        a=read(j/"audit.json")
        p=Path("runs")/a["run"]
        assert (j/"exit").read_text().strip().split()[-1]=="0"
        cfg=read(p/"config.json")
        expected=task("E05","place")[0]
        if a["pose"]=="turned":
            expected["q0"]=[0,0,0,1.57,0,0,0,.044,.044]*2
            expected["q0"][15]=.20
        assert cfg==expected==read(j/"registration.json")["cfg"]
        out=base/j.name
        out.mkdir()
        v=dict(job=j.name,source=read(j/"request")["source"],run=p.name,condition=a["condition"],
               pose=a["pose"],end=a["end"],sim_s=a["sim_s"],locked=a["locked"])
        results[j.name]=v
        pred=candidates(p,out)
        v.update(record_count=a["record_count"],unique_body_samples=len(pred[0]["series"]["rows"]),
                 pixels=optical(p,a),physical=physical(p,out,cfg,a),estimates=residuals(p,pred))
        with (out/"original.sha256").open("x") as f:
            for x in sorted(p.rglob("*")):
                if x.is_file():print(sha256(x.read_bytes()).hexdigest(), " "+str(x.relative_to(p)),file=f)
        print(j.name,p.name,a["end"],len(v["pixels"]),
              [(b["color"],b["placed"],b["zone_error_m"]) for b in v["physical"]["strict_by_object"]],flush=True)
        (out/"audit.json").write_text(json.dumps(v,allow_nan=False,indent=2))
    groups={}
    for key,r in results.items():
        with np.load(Path("runs")/r["run"]/"physics.npz") as f:
            groups[key]={n:sha256(f[n].tobytes()).hexdigest() for n in ("time","qpos","qvel","ctrl")}
    data=dict(trajectory_digests=groups,developer_runs=len(results),vlm_calls=0,extra_integrations=0,
        scope="Fresh development controls only. Three optical variants are one layout. Predictions use current sampled TCP, not foresight. Exact pre-solve matches only; end-of-trace estimates explicitly lagged. Color matching fixture only, not object identification. Original score and contacts unchanged.")
    (base/"audit.json").write_text(json.dumps(data,indent=2))


if __name__=="__main__":
    main(sys.argv[1:])
