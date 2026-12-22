"""Local evaluation only. Reuse clipha.py model and interpolation on exact RGB packets."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import time


QUERIES=("blue cube","red cube","yellow box","banana")
EXPECTED="d00ca85d6b859f9d07b7cfb8ef26fe9771cb275b34c9368f2ecf603139307f55"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def check_weights(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def infer(weights,folder,source_hash,device):
    start=time.monotonic_ns()
    dest=Path(os.environ["R04_OUTPUT"])
    weights=Path(weights).resolve(strict=True)
    folder=Path(folder).resolve(strict=True)
    raw=(folder/"audit.json").read_bytes()
    if digest(raw)!=source_hash or (folder/"exit").read_text().strip().split()[-1]!="0":
        raise ValueError("unregistered packet manifest")
    manifest=json.loads(raw)
    if check_weights(weights/"model.safetensors")!=EXPECTED:
        raise ValueError("unexpected model revision")
    import numpy as np
    import torch
    import transformers
    from PIL import Image
    from transformers import CLIPSegForImageSegmentation,CLIPSegProcessor
    if device not in ("cpu","cuda:0"):
        raise ValueError("explicit local CPU or dedicated laptop GPU only")
    torch.set_num_threads(3)
    proc=CLIPSegProcessor.from_pretrained(weights,local_files_only=True)
    model=CLIPSegForImageSegmentation.from_pretrained(
        weights,local_files_only=True,use_safetensors=True).eval().to(device)
    unique={}
    for key,a in manifest.items():
        for r in a["frames"]:
            ref=dict(tag=key,run=a["run"],camera=r["camera"],sim_s=r["sim_s"],
                     snapshot_id=r["snapshot_id"],kind=r["kind"])
            unique.setdefault(r["image_sha256"],[]).append(ref)
    meta=dict(model="CIDAS/clipseg-rd64-refined",weight_sha256=EXPECTED,device=device,
              gpu=torch.cuda.get_device_name() if device.startswith("cuda") else None,
              versions=dict(torch=torch.__version__,transformers=transformers.__version__),
              code_sha256=digest(Path(__file__).read_bytes()),queries=QUERIES,
              input_manifest=source_hash,pid=os.getpid(),unique_images=len(unique),
              occurrences=sum(map(len,unique.values())),load_s=(time.monotonic_ns()-start)/1e9,
              scope="Offline developer queries over restored RGB. No controller, VLM calls, action permission, or performance claim.")
    (dest/"meta.json").write_text(json.dumps(meta,indent=2))
    scores=dest/"outputs"
    scores.mkdir()
    print(json.dumps(meta),flush=True)
    with torch.inference_mode(),(dest/"rows.jsonl").open("x") as log:
        for i,(h,refs) in enumerate(unique.items(),1):
            data=(folder/"images"/(h+".png")).read_bytes()
            if digest(data)!=h:raise ValueError("image digest")
            image=Image.open(io.BytesIO(data)).convert("RGB")
            t=time.monotonic_ns()
            args=proc(text=list(QUERIES),images=[image]*len(QUERIES),
                      padding=True,return_tensors="pt").to(device)
            logits=model(**args).logits
            if logits.shape!=(len(QUERIES),352,352) or not torch.isfinite(logits).all():
                raise ValueError("unexpected logit shape or values")
            probs=torch.nn.functional.interpolate(logits[:,None,:,:],size=(image.height,image.width),
                            mode="bilinear",align_corners=False).sigmoid()[:,0].cpu().numpy()
            elapsed=(time.monotonic_ns()-t)/1e9
            filename=scores/(h+".npz")
            np.savez_compressed(filename,logits=logits.cpu().numpy(),
                                mask_packed=np.packbits(probs>=.5,axis=2))
            row=dict(ordinal=i,image_sha256=h,decoded_rgb_sha256=digest(image.tobytes()),references=refs,
                inputs={k:digest(v.cpu().numpy().tobytes()) for k,v in args.items()},
                output_sha256=digest(filename.read_bytes()),elapsed_s=elapsed,
                max_response=probs.max((1,2)).tolist(),mask_pixels=(probs>=.5).sum((1,2)).tolist())
            print(json.dumps(row),file=log,flush=True)
            if i==1 or i%20==0:print("images",i,"of",len(unique),flush=True)
    result=dict(meta,processed=len(unique),elapsed_s=(time.monotonic_ns()-start)/1e9,
                peak_allocated_bytes=torch.cuda.max_memory_allocated() if device.startswith("cuda") else None,
                rows_sha256=check_weights(dest/"rows.jsonl"))
    (dest/"audit.json").write_text(json.dumps(result,indent=2))
    print("complete",result["processed"],result["elapsed_s"],flush=True)


if __name__=="__main__":
    if sys.argv[1]=="isolated":
        infer(*sys.argv[2:])
    else:
        python=Path(sys.argv[1]).absolute()
        os.execve(python,[str(python),"-I","-B",str(Path(__file__).resolve()),"isolated",*sys.argv[2:]],
                  dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",TOKENIZERS_PARALLELISM="false",
                       CUDA_VISIBLE_DEVICES="0",CUDA_DEVICE_ORDER="PCI_BUS_ID"))
