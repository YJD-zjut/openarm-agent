"""On-demand original images for explicitly requested archived time ranges."""
from copy import deepcopy
from hashlib import sha256
import base64
import time
from rua_r04.history import History
from rua_r04b.review import fetch
from rua_r05m.evidence import window
from rua_r05m.motion_hypotheses import MotionEvidence


def collect(policy,sim,start_s,end_s,cameras=None,source_kind="all",include_images=False):
    if source_kind not in ("all","recorded_view","snapshot") or type(include_images) is not bool:
        raise ValueError("invalid window options")
    result=window(sim,start_s,end_s,cameras)
    if source_kind!="all":
        result["frames"]=[r for r in result["frames"] if r["kind"]==source_kind]
        result["latest_available_sample_s_across_sources"]=result.pop("latest_available_sample_s")
    result.update(source_kind=source_kind,action_snapshot=False,dispatch_authorization=None,
                  image_output_requested=include_images)
    if not include_images:
        return result
    packets=[]
    for row in result["frames"]:
        if row["kind"]=="snapshot":
            r=fetch(sim,row["snapshot_id"],row["camera"])
            data=r["_images"]
        else:
            r=History.call(policy,sim,"read_watch_images",
                           dict(reference=row["reference"],revisions=[row["revision"]]),None)
            if r.get("error"):
                raise ValueError(r["error"])
            data=r["_images"]
            ref,=r["frames"]
            if (ref["state_id"],ref["camera"],ref["time_s"])!=(row["snapshot_id"],row["camera"],row["sim_s"]):
                raise ValueError("window identity mismatch")
            row["archive_evidence"]=ref["evidence"]
        label,picture=data
        encoded=picture["image_url"]["url"].split(",",1)[1]
        row["image_sha256"]=sha256(base64.b64decode(encoded,validate=True)).hexdigest()
        row["image_ordinal"]=len(packets)//2+1
        packets.extend([dict(label,text=label["text"]+" / "+row["snapshot_id"]),picture])
    return dict(result,image_count=len(packets)//2,_images=packets,read_ns=time.monotonic_ns(),
                outcome="Archive output only. Missing sampling, occlusion, delivery and recognition are separate.")


class WindowReview(MotionEvidence):
    """Existing time-index query plus voluntary images. No auto-capture or hidden selection."""
    def setup(self):
        cfg,api,prompt,budget=super().setup()
        api=deepcopy(api)
        tool,=[x["function"]for x in api if x["function"]["name"]=="observation_window"]
        tool["parameters"]["properties"].update(
            source_kind=dict(type="string",enum=["all","recorded_view","snapshot"]),
            include_images=dict(type="boolean",description="可选，返回检索范围内每张原图。默认只给索引。"))
        tool["description"]+=" 可按来源筛选已有快照(snapshot)或订阅(recorded_view)，含两端。可选附原图；不补拍，历史图无动作许可。"
        return cfg,api,prompt,budget

    def call(self,sim,name,args,events):
        if name!="observation_window" or not ({"source_kind","include_images"}&args.keys()):
            return super().call(sim,name,args,events)
        try:
            return collect(self,sim,**args)
        except (ValueError,TypeError,IndexError,KeyError,OSError) as exc:
            return dict(error=str(exc)[:200],dispatched=False,dispatch_authorization=None)

    def images_for(self,sim,name,args,result):
        if name=="observation_window":
            return result.pop("_images",[])
        return super().images_for(sim,name,args,result)
