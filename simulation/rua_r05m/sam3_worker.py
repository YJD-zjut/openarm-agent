"""Existing SAM3 behind the existing request-bound bridge; no robot authority."""
import base64
import faulthandler
import io
import json
import os
from pathlib import Path
import signal
import sys
import time
from rua_r05m.progress import RequestProgress
from rua_r05m.sam3_probe import sha

WEIGHTS='6d06f0a5f84e435071fe6603e61d0b4cc7b40e0d39d487cfd4d67d8cc11cc14a'


def main():
    channel=sys.stdout
    sys.stdout=sys.stderr
    faulthandler.register(signal.SIGUSR1,file=sys.stderr,all_threads=True)
    import numpy as np
    import torch
    from PIL import Image
    from transformers import Sam3Model, Sam3Processor
    root=Path(sys.argv[1])
    assert sha(root/'model.safetensors')==WEIGHTS
    processor=Sam3Processor.from_pretrained(root,local_files_only=True)
    model,info=Sam3Model.from_pretrained(root,local_files_only=True,use_safetensors=True,
        attn_implementation='eager',dtype=torch.float32,output_loading_info=True)
    assert not any(info.get(k) for k in ('missing_keys','mismatched_keys','error_msgs'))
    assert all(k.startswith(('tracker_model.','tracker_neck.'))for k in info.get('unexpected_keys',[]))
    model.eval().cuda()
    print(json.dumps(dict(ready=True,revision=WEIGHTS,profile='sam3-existing-rgb',
        model='SAM3-71ca477',authority='segmentation estimates only')),file=channel,flush=True)
    for line in sys.stdin:
        request=json.loads(line)
        identity=request.pop('_monitor')
        assert identity['request_id']==request['client_request_id'] and identity['worker_pid']==os.getpid()
        journal=RequestProgress(os.environ['R05_PROGRESS_ROOT'],identity)
        try:
            query=request['description']
            if not isinstance(query,str) or not query.strip():raise ValueError('nonempty description required')
            raw=base64.b64decode(request['image_base64'],validate=True)
            import hashlib
            if hashlib.sha256(raw).hexdigest()!=request['image_sha256']:raise ValueError('image identity mismatch')
            image=Image.open(io.BytesIO(raw)).convert('RGB')
            if [image.width,image.height]!=request['image_size']:raise ValueError('image size mismatch')
            journal.record('segmentation_inputs_verified',image_sha256=request['image_sha256'],
                source=request['source'],query=query)
            start=time.monotonic()
            journal.record('segmentation_forward_started',source=request['source'])
            with torch.inference_mode():
                inputs=processor(images=image,text=query,return_tensors='pt').to('cuda')
                prediction=model(**inputs)
                assert all(torch.isfinite(v).all()for v in
                    (prediction.pred_masks,prediction.pred_boxes,prediction.pred_logits))
                result=processor.post_process_instance_segmentation(prediction,
                    threshold=.5,mask_threshold=.5,target_sizes=[(image.height,image.width)])[0]
                masks=result['masks'].bool().cpu().numpy()
                scores=result['scores'].cpu().numpy()
                boxes=result['boxes'].cpu().numpy()
            raw_shape=list(masks.shape)
            if len(scores)==0 and masks.size==0:masks=masks.reshape(0,image.height,image.width)
            if masks.shape!=(len(scores),image.height,image.width):raise ValueError('nonempty mask shape mismatch')
            packed=io.BytesIO()
            np.savez_compressed(packed,masks=masks)
            response=dict(client_request_id=identity['request_id'],source=request['source'],
                description=query,image_sha256=request['image_sha256'],weights_sha256=WEIGHTS,
                instances=len(scores),scores=scores.tolist(),boxes_xyxy=boxes.tolist(),
                mask_array_sha256=hashlib.sha256(masks.tobytes()).hexdigest(),
                masks_npz_base64=base64.b64encode(packed.getvalue()).decode(),
                raw_postprocess_mask_shape=raw_shape,inference_s=time.monotonic()-start,
                score_threshold=.5,mask_threshold=.5,physical_identity=None,grasp_authorized=False,
                limitation='Model estimates on the identified image, not object truth, full geometry or collision permission.')
            journal.finish('completed',segmentation_instances=len(scores),autoregressive_generation=False)
        except Exception as exc:
            journal.finish('failed',error=type(exc).__name__,partial=True)
            response=dict(client_request_id=identity['request_id'],error=type(exc).__name__,
                reason=str(exc),inference_result_unknown=True,grasp_authorized=False)
        print(json.dumps(response,allow_nan=False),file=channel,flush=True)


if __name__=='__main__':main()
