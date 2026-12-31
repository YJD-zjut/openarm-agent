"""Offline comparison of scheduling cost, publication, delivery and effect."""
from datetime import datetime
import json
import os
from pathlib import Path

from .effects import lines, read
from .paired_effects import main as paired


def elapsed(job):
    def time(name):
        return datetime.fromisoformat((job/name).read_text().split()[0].replace(",","."))
    return (time("exit")-time("start")).total_seconds()


def summarize(r, job):
    run = Path("runs")/r["run"]
    events = read(run/"events.json")
    result, = [e["result"] for e in events["calls"] if e["tool"]=="read_motion_index"]
    log = lines(run/(result["index_id"]+".changes.jsonl"))
    flag = log[0]
    stream = {e["revision"]:e for e in lines(run/"stream.jsonl")}
    price = r["receipt"]
    receipts = price["receipts"]
    planned = [e for e in log if e["event"]=="selected"]
    got = [e for e in log if e["event"]=="prepared"]
    timeline = []
    for q,s,a in zip(receipts,planned,got,strict=True):
        step = q["step"]
        newest = s["latest_revision"]
        assert a["sample"] == s["sample"] and s["sample"]["camera_revision"]==step
        assert s["ns"]<=q["start_ns"]<=q["end_ns"]<=a["ns"]
        assert stream[newest]["published_ns"] <= s["ns"]
        assert a["result"]["backend"]["client_request_id"]==q["id"]
        # Reconstruct the actual available prefix at this consumer (not a
        # hypothetical latest revision retrieved from the future run archive).
        visible = [x["sample"] for x in log if x["event"]=="indexed" and x["ns"]<=s["ns"]]
        assert visible[-1]["camera_revision"]==newest
        peak = max((p for p in visible if p["overlap"]["mean_change"] is not None),
                   key=lambda p:p["overlap"]["mean_change"])
        assert peak["camera_revision"]==step
        if flag.get("after_sample") and s["reason"]=="opt_in_prefetch":
            assert newest>step and visible[-1]["overlap"]["mean_change"] is not None
        timeline.append(dict(selected=step,at_revision=newest,reason=s["reason"],
                             adopted_in_response=q["id"]==price["used"],
                             prepared_minus_request_s=(a["ns"]-price["requested_ns"])/1e9))
    chosen, = [x for x in timeline if x["adopted_in_response"]]
    if flag.get("after_sample"):
        assert result["initial_task"]==result["index_task"]==result["producer_task"]==result["latest_task"]
        assert result["consumer_task"]["index"]==1 and not result["missing_revision_ranges"]
    return dict(forwards=len(receipts), timeline=timeline, service_to_read=chosen,
        elapsed_unit_s=elapsed(job), read_ms=price["delivery_ms"], simulation_s=r["sim_s"],
        experiment_wall_s=r["wall_s"], index_cpu_wall_s=price["index_ns"]/1e9,
        summed_inference_s=sum(z["inference_s"] for z in receipts),
        max_allocated_B=max(z["peak_B"] for z in receipts), score=r["error_xy_m"],
        grounded_support_s=r["supported_s"], current_contact=r["bilateral_end"],
        withdrawal_m=r["withdraw_m"], neighbour_contacts=r["marker_other_contact_samples"])


def main():
    out=Path(os.environ["R04_OUTPUT"])
    arrangement=[("BL8","BL10"),("BL9","BL11"),("BL2R","BL10"),("BL4","BL11")]
    cases=paired(arrangement)
    rows={}
    for label in ("BL2R","BL8","BL10","BL4","BL9","BL11"):
        r=cases[label]
        s=rows[label]=summarize(r,out.parent/r["job"])
        print(label,s["forwards"],[round(s[k],3) for k in ("summed_inference_s","read_ms",
              "experiment_wall_s","elapsed_unit_s")],s["service_to_read"],flush=True)
    (out/"schedule.json").write_text(json.dumps(rows,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
