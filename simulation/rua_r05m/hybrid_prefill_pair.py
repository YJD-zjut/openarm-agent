"""Explicit diagnostic replicates only; never a normal robot worker.

Original preprocessing and all tokens/images/positions are delegated unchanged.
An installed-file SHA guard and local model-instance adaptation prevent hotpatches
to other services. A short match is not proof of long/multimodal equivalence.
"""
import json
import os
from pathlib import Path
import sys
import time
from types import MethodType

from rua_r05m import worker
from rua_r05m.hybrid_prefill import candidate_forward


def compare(request, index, native, processor, model, device, dtype, stops, capacity):
    from transformers.models.qwen3_5.modeling_qwen3_5 import Qwen3_5DynamicCache, Qwen3_5GatedDeltaNet
    clean = dict(request)
    identity = clean.pop('_monitor')
    root = Path(os.environ['R05_PROGRESS_ROOT']).parent/'hybrid-comparison'/identity['request_id']
    root.mkdir(parents=True, exist_ok=False)
    evidence = dict(identity=identity, chunk_size=int(os.environ['R05_DIAGNOSTIC_PREFILL_CHUNK']),
        scope='Explicit baseline/candidate diagnostic replicates, no robot; unchanged original complete inputs and model capacity. No production or long-context claim.')
    def save(phase):
        evidence.update(phase=phase,wall_ns=time.time_ns())
        (root/'comparison.json').write_text(json.dumps(evidence,indent=2))
    adapted = candidate_forward()
    layers = [m for m in model.modules() if isinstance(m,Qwen3_5GatedDeltaNet)]
    assert layers
    class Candidate:
        def __getattr__(self,key):return getattr(model,key)
        def generate(self,**kwargs):
            assert 'past_key_values' not in kwargs and 'prefill_chunk_size' not in kwargs
            evidence['linear_layers_adapted'] = len(layers)
            old = [m.forward for m in layers]
            try:
                for layer in layers:layer.forward=MethodType(adapted,layer)
                return model.generate(**kwargs,
                    past_key_values=Qwen3_5DynamicCache(model.config.text_config),
                    prefill_chunk_size=evidence['chunk_size'])
            finally:
                for layer,forward in zip(layers,old):layer.forward=forward
                evidence['model_methods_restored']=all(m.forward==f for m,f in zip(layers,old))
    try:
        save('baseline_started');start=time.monotonic()
        baseline=worker.original(clean,index,native,processor,model,device,dtype,stops,capacity)
        evidence.update(baseline=baseline,baseline_seconds=time.monotonic()-start)
        save('candidate_started');start=time.monotonic()
        candidate=worker.turn(request,index,native,processor,Candidate(),device,dtype,stops,capacity)
        evidence.update(candidate=candidate,candidate_seconds=time.monotonic()-start,
            exact_match={k:baseline.get(k)==candidate.get(k)for k in ('token_ids','choices','error','stop','usage')})
        save('pair_completed')
        return candidate
    except BaseException as exc:
        evidence.update(exception_type=type(exc).__name__,exception=repr(exc))
        save('pair_exception')
        raise


worker.base.turn=compare
if __name__=='__main__':worker.base.main(Path(sys.argv[1]),sys.argv[2])
