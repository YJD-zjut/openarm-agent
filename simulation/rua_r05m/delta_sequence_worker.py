"""Opt-in isolated diagnostic worker; original full model inputs preserved."""
import json,os,sys
from pathlib import Path
from rua_r05m import worker
from rua_r05m.delta_sequence import delegated


def turn(request,index,native,processor,model,device,dtype,stops,capacity):
    from transformers.models.qwen3_5.modeling_qwen3_5 import Qwen3_5GatedDeltaNet
    layers=[m for m in model.modules()if isinstance(m,Qwen3_5GatedDeltaNet)]
    assert layers
    originals=[layer.chunk_gated_delta_rule for layer in layers]
    root=Path(os.environ['R05_PROGRESS_ROOT']).parent
    identity=request['_monitor']
    evidence=dict(identity=identity,linear_layers=len(layers),processing_granularity=512,
        full_model_inputs_unchanged=True,scope='Isolated diagnostic, no robot or automatic adoption.')
    try:
        for layer,original in zip(layers,originals):layer.chunk_gated_delta_rule=delegated(original,512)
        return worker.turn(request,index,native,processor,model,device,dtype,stops,capacity)
    finally:
        for layer,original in zip(layers,originals):layer.chunk_gated_delta_rule=original
        evidence['methods_restored']=all(m.chunk_gated_delta_rule==f for m,f in zip(layers,originals))
        (root/(identity['request_id']+'.adaptation.json')).write_text(json.dumps(evidence,indent=2))


worker.base.turn=turn
if __name__=='__main__':worker.base.main(Path(sys.argv[1]),sys.argv[2])
