"""Existing CLIPSeg, resident behind the existing request-bound local bridge."""
import base64
import faulthandler
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import sys
import time

from rua_r05m.progress import RequestProgress

WEIGHTS='d00ca85d6b859f9d07b7cfb8ef26fe9771cb275b34c9368f2ecf603139307f55'

def main():
    channel=sys.stdout;sys.stdout=sys.stderr
    faulthandler.register(signal.SIGUSR1,file=sys.stderr,all_threads=True)
    import numpy as np
    import torch
    import transformers
    from PIL import Image
    from transformers import CLIPSegForImageSegmentation,CLIPSegProcessor
    root=Path(sys.argv[1]);device=sys.argv[2]
    if device not in ('cpu','cuda'):raise ValueError('explicit cpu or cuda required')
    with (root/'model.safetensors').open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=WEIGHTS:raise ValueError('weights changed')
    torch.set_num_threads(3)
    begin=time.monotonic_ns()
    processor=CLIPSegProcessor.from_pretrained(root,local_files_only=True)
    model=CLIPSegForImageSegmentation.from_pretrained(root,local_files_only=True,use_safetensors=True).eval().to(device)
    processor_files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in root.glob('*.json')}
    ready=dict(ready=True,revision=WEIGHTS,profile='existing-clipseg-professional',
               device=device,model='CIDAS/clipseg-rd64-refined',worker_pid=os.getpid(),
               versions=dict(torch=torch.__version__,transformers=transformers.__version__),
               processor_files=processor_files,model_load_s=(time.monotonic_ns()-begin)/1e9,
               authority='model-response probabilities only; no robot execution or semantic identity')
    print(json.dumps(ready),file=channel,flush=True)
    count=0
    for line in sys.stdin:
        request=json.loads(line);identity=request.pop('_monitor')
        if identity['worker_pid']!=os.getpid() or identity['model_revision']!=WEIGHTS:
            raise ValueError('foreign worker identity')
        journal=RequestProgress(os.environ['R05_PROGRESS_ROOT'],identity)
        forwarding=False
        try:
            query=request['description']
            if not isinstance(query,str) or not 0<len(query.strip())<=160:raise ValueError('invalid description')
            data=base64.b64decode(request['image_base64'],validate=True)
            if hashlib.sha256(data).hexdigest()!=request['image_sha256']:raise ValueError('image identity mismatch')
            image=Image.open(io.BytesIO(data)).convert('RGB')
            if [image.width,image.height]!=request['image_size'] or image.width*image.height>2_100_000:
                raise ValueError('image dimensions')
            journal.record('segmentation_inputs_verified',source=request['source'],image_sha256=request['image_sha256'])
            start=time.monotonic_ns()
            inputs=processor(text=[query],images=[image],padding=True,return_tensors='pt').to(device)
            tensor_hash={k:hashlib.sha256(v.detach().cpu().numpy().tobytes()).hexdigest() for k,v in inputs.items()}
            journal.record('segmentation_forward_started',device=device)
            forwarding=True;count+=1
            with torch.inference_mode():
                logits=model(**inputs).logits.reshape(1,1,352,352)
                probs=torch.nn.functional.interpolate(logits,size=(image.height,image.width),mode='bilinear',align_corners=False).sigmoid()[0,0].cpu().numpy()
            if not np.isfinite(probs).all():raise ValueError('nonfinite model response')
            elapsed=(time.monotonic_ns()-start)/1e9
            packed=io.BytesIO();np.savez_compressed(packed,probability=probs.astype('<f4'))
            response=dict(client_request_id=identity['request_id'],source=request['source'],
                description=query,image_sha256=request['image_sha256'],weights_sha256=WEIGHTS,device=device,
                probability_npz_base64=base64.b64encode(packed.getvalue()).decode(),
                probability_array_sha256=hashlib.sha256(probs.astype('<f4').tobytes()).hexdigest(),
                input_tensor_sha256=tensor_hash,forward_index=count,inference_s=elapsed,query_count=1,
                model_eval=not model.training,autoregressive_generation=False,
                gpu_peak_allocated_bytes=torch.cuda.max_memory_allocated() if device=='cuda' else None,
                gpu_peak_reserved_bytes=torch.cuda.max_memory_reserved() if device=='cuda' else None,
                physical_identity=None,grasp_authorized=False)
            journal.finish('completed',professional_forward_index=count,autoregressive_generation=False)
        except Exception as exc:
            journal.finish('failed',error=type(exc).__name__,partial=forwarding)
            response=dict(client_request_id=identity['request_id'],error=type(exc).__name__,reason=str(exc),
                          forward_started=forwarding,inference_result_unknown=forwarding,grasp_authorized=False)
        print(json.dumps(response,allow_nan=False),file=channel,flush=True)

if __name__=='__main__':main()
