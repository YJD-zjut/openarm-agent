"""Materialize the public observation_window image path on actual archived stores."""
import base64
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

from jsonschema import validate
from PIL import Image
import numpy as np

from rua_perception.observation import Identity
from rua_r05m.evidence import window
from rua_r05m.window_pixels import WindowReview
from rua_r05m.transfer_review import load_stream
from rua_r05m.motion_hypotheses import MotionEvidence


def restore(p):
    if (p/"stream.jsonl").exists():
        s,_=load_stream(p)
    else:
        s=SimpleNamespace(run=p,subscriptions={})
    s.cameras_by_id={}
    s.snap=None
    s.ops=[]
    data={}
    for f in p.glob("*.body.json"):
        sid=f.name.split(".")[0]
        b=json.loads(f.read_bytes())["measurement"]
        data[sid]=b
        for camera in ("d415","d435"):
            im=np.asarray(Image.open(p/(sid+camera+".png")).convert("RGB"))
            identity=Identity(sid,sid,camera,b["time_s"],b["frame"],"restored_native_archive")
            s.cameras_by_id[sid,camera]=SimpleNamespace(identity=identity,rgb=im)
    s.memory=SimpleNamespace(body=lambda sid:dict(measurement=data[sid]))
    return s


def main(args):
    root=Path(os.environ["R04_OUTPUT"])
    policy=WindowReview("change")
    old=MotionEvidence("change")
    cfg,api,prompt,budget=policy.setup()
    prev=old.setup()
    assert (cfg,prompt,budget,policy.system)==(prev[0],prev[2],prev[3],old.system)
    name="observation_window"
    assert len(api)==len(prev[1]) and [t for t in api if t not in prev[1]][0]["function"]["name"]==name
    assert [t for t in api if t["function"]["name"]!=name]==[t for t in prev[1] if t["function"]["name"]!=name]
    out={}
    images=root/"images"
    images.mkdir()
    for a in args:
        label,text=a.split("=",1)
        p=Path(text)
        s=restore(p)
        tools=policy.tools_for(s,api)
        schema,=[t["function"]["parameters"]for t in tools if t["function"]["name"]==name]
        def query(**kw):
            x=dict(start_s=1.,end_s=5.,**kw)
            validate(x,schema)
            policy.validate_arguments(s,name,x,tools)
            r=policy.call(s,name,x,None)
            packets=policy.images_for(s,name,x,r)
            assert "_images" not in r
            return r,packets
        result,empty=query()
        assert result==window(s,1.,5.) and empty==[]
        frames=[]
        for kind in ("snapshot","recorded_view"):
            selected,packets=query(source_kind=kind,include_images=True)
            assert not selected["action_snapshot"] and selected["dispatch_authorization"] is None
            assert not selected["new_capture"] and len(packets)==2*len(selected["frames"])
            assert selected["frames"]==sorted(selected["frames"],key=lambda x:(x["sim_s"],x["snapshot_id"],x["camera"]))
            for idx,r in enumerate(selected["frames"]):
                label_packet,img=packets[2*idx:2*idx+2]
                assert r["snapshot_id"] in label_packet["text"] and r["image_ordinal"]==idx+1
                raw=base64.b64decode(img["image_url"]["url"].split(",",1)[1],validate=True)
                h=sha256(raw).hexdigest()
                assert h==r["image_sha256"]
                restored=np.asarray(Image.open(BytesIO(raw)))
                stem=r["snapshot_id"]+r["camera"]
                if kind=="snapshot":
                    source=np.asarray(Image.open(p/(stem+".png")))
                else:
                    with np.load(p/"stream"/(stem+".npz"),allow_pickle=False) as saved:source=saved["rgb"]
                assert np.array_equal(source,restored)
                path=images/(h+".png")
                if path.exists():assert path.read_bytes()==raw
                else:path.write_bytes(raw)
                frames.append(dict(r,packet_label=label_packet["text"]))
        assert len(frames)==len(result["frames"])
        if s.subscriptions:
            log=next(iter(s.subscriptions.values())).log
            target=next(e for e in log if 1<=e["time_s"]<=5)
            original=target["evidence"]
            target["evidence"]="wrong"
            failed,payload=query(source_kind="recorded_view",include_images=True)
            assert failed["dispatched"] is False and not payload
            target["evidence"]=original
        assert not s.ops and s.snap is None
        out[label]=dict(run=p.name,frames=frames,default_unchanged=True,simulator_or_model_calls=0,
                        source_kind="developer optical control" if s.subscriptions else "original autonomous archive",
                        scope="New opt-in API output on restored captures, not historical delivery to VLM. No image selection by color, task or event truth.")
        print(label,len(frames),sum(f["kind"]=="recorded_view" for f in frames),flush=True)
        (root/"audit.json").write_text(json.dumps(out,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main(sys.argv[1:])
