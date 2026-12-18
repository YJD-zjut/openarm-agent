"""Inference-only Qwen3.5 text query tiling. Never split the softmax/key axis."""
import torch
from transformers.models.qwen3_5 import modeling_qwen3_5 as qwen

original = qwen.eager_attention_forward


def tiled(module, query, key, value, attention_mask, **kwargs):
    n = query.size(-2)
    if (not isinstance(module, qwen.Qwen3_5Attention) or n <= 512 or module.training
            or torch.is_grad_enabled() or kwargs.get('output_attentions')
            or getattr(module.config, 'output_attentions', False)):
        return original(module,query,key,value,attention_mask,**kwargs)
    if attention_mask is None or attention_mask.shape[-2] != n:
        return original(module,query,key,value,attention_mask,**kwargs)
    chunks = []
    for start in range(0,n,512):
        rows = slice(start,start+512)
        chunks.append(original(module,query[...,rows,:],key,value,
                               attention_mask[...,rows,:],**kwargs)[0])
    return torch.cat(chunks,dim=1), None


if __name__=='__main__':
    from pathlib import Path
    import sys
    from native_boolean_worker import native
    qwen.eager_attention_forward = tiled
    native.main(Path(sys.argv[1]),sys.argv[2])
