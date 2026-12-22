"""Opt-in short non-robot compatibility pair for installed Transformers prefill.

Not a production worker: baseline and candidate are deliberate diagnostic
replicates, not replayed unknown requests. Token/context/output limits unchanged.
"""
import json
import os
from pathlib import Path
import sys
import time
from rua_r05m import worker


def compare(request, index, native, processor, model, device, dtype, stops, capacity):
    import torch
    clean=dict(request)
    identity=clean.pop('_monitor')
    root=Path(os.environ['R05_PROGRESS_ROOT']).parent/'prefill-comparison'/identity['request_id']
    root.mkdir(parents=True,exist_ok=False)
    evidence=dict(identity=identity,chunk_size=int(os.environ['R05_DIAGNOSTIC_PREFILL_CHUNK']),
                  scope='Explicit diagnostic replicate; no robot, inference budget or baseline adoption.')

    def save(phase):
        evidence.update(phase=phase,wall_ns=time.time_ns())
        (root/'comparison.json').write_text(json.dumps(evidence,indent=2))

    save('baseline_started')
    start=time.monotonic()
    try:
        baseline=worker.original(clean,index,native,processor,model,device,dtype,stops,capacity)
        evidence.update(baseline=baseline,baseline_seconds=time.monotonic()-start)
        save('baseline_completed')
        class Candidate:
            def __getattr__(self,key):return getattr(model,key)
            def generate(self,**kwargs):
                # Installed GenerationMixin handles the full original input.
                # Never truncate, retokenize, drop images or change positions.
                return model.generate(**kwargs,prefill_chunk_size=evidence['chunk_size'])
        save('candidate_started')
        start=time.monotonic()
        candidate=worker.turn(request,index,native,processor,Candidate(),device,dtype,stops,capacity)
        evidence.update(candidate=candidate,candidate_seconds=time.monotonic()-start,
            exact_match={k:baseline.get(k)==candidate.get(k) for k in
                         ('token_ids','choices','error','stop','usage')})
        save('pair_completed')
        if not all(evidence['exact_match'].values()):
            raise ValueError('Diagnostic prefill candidate differs; no automatic adoption')
        return candidate
    except BaseException as exc:
        evidence.update(exception_type=type(exc).__name__,exception=repr(exc))
        save('pair_exception')
        raise


worker.base.turn=compare
if __name__=='__main__':worker.base.main(Path(sys.argv[1]),sys.argv[2])
