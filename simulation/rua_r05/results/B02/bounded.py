"""B182. Reuse Monitor's delta delegation; split only independent MLP positions."""
import torch
from rua_r05m.delta_sequence import delegated
import cpu

load=cpu.AutoModelForImageTextToText.from_pretrained

def split(fn):
    def run(x):
        if x.shape[1]<=512:return fn(x)
        return torch.cat([fn(part) for part in x.split(512,dim=1)],dim=1)
    return run

def bounded(*args,**kwargs):
    model=load(*args,**kwargs)
    counts=[0,0]
    for layer in model.modules():
        if type(layer).__name__=='Qwen3_5GatedDeltaNet':
            layer.chunk_gated_delta_rule=delegated(layer.chunk_gated_delta_rule)
            counts[0]+=1
        if type(layer).__name__=='Qwen3_5MLP':
            layer.forward=split(layer.forward)
            counts[1]+=1
    print('delta and MLP',counts,flush=True)
    assert counts==[24,32]
    return model

if __name__=='__main__':
    cpu.AutoModelForImageTextToText.from_pretrained=bounded
    cpu.main()
