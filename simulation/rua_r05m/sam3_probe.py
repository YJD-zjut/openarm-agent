"""Offline existing SAM3 assets on immutable archived images, never robot dispatch.

Reuses the deployed sam35.py Transformers eager/FP32 inference path. This
adapter adds request-bound evidence and saves all returned instances, without
the historical display-only top-three truncation. Masks are model estimates.
"""
import faulthandler
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time

os.environ.update(HF_HUB_OFFLINE='1', TOKENIZERS_PARALLELISM='false')


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    import numpy as np
    from PIL import Image
    import torch
    import transformers
    from transformers import Sam3Model, Sam3Processor
    manifest_path, output = map(Path, sys.argv[1:])
    manifest = json.loads(manifest_path.read_text())
    output.mkdir(exist_ok=True)
    faulthandler.register(signal.SIGUSR1, all_threads=True)
    state = dict(run_id=manifest['run_id'], manifest_sha256=sha(manifest_path),
                 pid=os.getpid(), cuda_visible_devices=os.environ.get('CUDA_VISIBLE_DEVICES'),
                 stage='assets_check', completed=[], generated_tokens=None,
                 meaning='Segmentation forward passes; not autoregressive text generation.')

    def progress(stage, **fields):
        state.update(stage=stage, updated_wall_ns=time.time_ns(), **fields)
        tmp=output/'progress.tmp'
        tmp.write_text(json.dumps(state, indent=2))
        tmp.replace(output/'progress.json')
        print(json.dumps(dict(stage=stage, request_id=state.get('request_id'),
                              completed=len(state['completed']))), flush=True)

    try:
        progress('assets_check')
        weights=Path(manifest['model_directory'])
        assert sha(weights/'model.safetensors') == manifest['weights_sha256']
        (output/'environment.json').write_text(json.dumps(dict(
            torch=torch.__version__, transformers=transformers.__version__,
            weights_sha256=manifest['weights_sha256'], license_sha256=sha(weights/'LICENSE'),
            dtype='float32', attention='eager', device=torch.cuda.get_device_name(0)), indent=2))
        torch.manual_seed(manifest['seed'])
        progress('model_loading')
        processor=Sam3Processor.from_pretrained(weights, local_files_only=True)
        model, info=Sam3Model.from_pretrained(weights, local_files_only=True,
            use_safetensors=True, attn_implementation='eager', dtype=torch.float32,
            output_loading_info=True)
        (output/'loading.json').write_text(json.dumps(info, default=str, indent=2))
        assert not any(info.get(k) for k in ('missing_keys','mismatched_keys','error_msgs'))
        assert all(k.startswith(('tracker_model.','tracker_neck.')) for k in info.get('unexpected_keys', []))
        model.eval().cuda()
        progress('ready')
        for case in manifest['cases']:
            image_path=manifest_path.parent/case['image']
            assert sha(image_path)==case['image_sha256']
            image=Image.open(image_path).convert('RGB')
            for index, query in enumerate(case['queries']):
                request_id=f"{manifest['run_id']}/{case['id']}/{index}"
                prefix=output/f"{case['id']}-{index}"
                assert not prefix.with_suffix('.json').exists(), 'Never overwrite a prior inference'
                # A new request must not inherit the last request's result or
                # duration in a later failure diagnostic.
                for key in ('inference_s','instances','error_type','error'):
                    state.pop(key, None)
                progress('inference_started', request_id=request_id, query=query,
                         image_sha256=case['image_sha256'])
                start=time.monotonic()
                torch.cuda.reset_peak_memory_stats()
                with torch.inference_mode():
                    inputs=processor(images=image, text=query, return_tensors='pt').to('cuda')
                    prediction=model(**inputs)
                    assert all(torch.isfinite(v).all() for v in
                               (prediction.pred_masks, prediction.pred_boxes, prediction.pred_logits))
                    result=processor.post_process_instance_segmentation(prediction,
                        threshold=manifest['score_threshold'], mask_threshold=manifest['mask_threshold'],
                        target_sizes=[(image.height, image.width)])[0]
                    masks=result['masks'].bool().cpu().numpy()
                    scores=result['scores'].cpu().numpy()
                    boxes=result['boxes'].cpu().numpy()
                torch.cuda.synchronize()
                elapsed=time.monotonic()-start
                np.savez_compressed(prefix.with_suffix('.raw.npz'), masks=masks, scores=scores, boxes=boxes)
                raw_shape=list(masks.shape)
                # Transformers can leave a zero-instance tensor at its native
                # mask resolution. Only normalize that exact empty case; never
                # accept a missing mask for a nonzero instance.
                if len(scores)==0 and masks.size==0:
                    masks=masks.reshape(0,image.height,image.width)
                assert masks.shape==(len(scores), image.height, image.width), (masks.shape,len(scores))
                np.savez_compressed(prefix.with_suffix('.npz'), masks=masks)
                meta=dict(request_id=request_id, case=case['id'], query=query,
                    source=case['source'], image_sha256=case['image_sha256'],
                    score_threshold=manifest['score_threshold'], mask_threshold=manifest['mask_threshold'],
                    instances=len(scores), scores=scores.tolist(), boxes_xyxy=boxes.tolist(),
                    raw_postprocess_mask_shape=raw_shape,
                    pixels=[int(m.sum()) for m in masks], mask_array_sha256=hashlib.sha256(masks.tobytes()).hexdigest(),
                    processed_pixels_sha256=hashlib.sha256(inputs.pixel_values.cpu().numpy().tobytes()).hexdigest(),
                    input_ids=inputs.input_ids.tolist(), inference_s=elapsed,
                    peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                    physical_identity=None, grasp_authorized=False,
                    limitation='Text-conditioned segmentation estimates, not object truth, complete geometry, carrying or collision permission.')
                prefix.with_suffix('.json').write_text(json.dumps(meta, indent=2))
                state['completed'].append(request_id)
                progress('inference_completed', inference_s=elapsed, instances=len(scores))
                del inputs, prediction, result
        del model
        torch.cuda.empty_cache()
        progress('complete', request_id=None)
    except BaseException as exc:
        progress('failed', error_type=type(exc).__name__, error=repr(exc))
        raise


if __name__=='__main__':main()
