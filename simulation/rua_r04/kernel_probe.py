"""Standalone inference attention probe. No model, physical state or control objects."""
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import time

import torch
from torch.nn.attention import SDPBackend,sdpa_kernel
from transformers.models.qwen3_5 import modeling_qwen3_5 as qwen

out=Path(os.environ['R04_OUTPUT'])
torch.manual_seed(31)
results=[]
with torch.inference_mode():
    for qlen,klen in ((64,64),(257,257),(1,512)):
        q=torch.randn(1,16,qlen,256,device='cuda',dtype=torch.float16)
        k=torch.randn(1,4,klen,256,device='cuda',dtype=torch.float16)
        v=torch.randn_like(k)
        k=qwen.repeat_kv(k,4);v=qwen.repeat_kv(v,4)
        causal=qlen>1
        mask=torch.zeros((qlen,klen),device='cuda',dtype=torch.float16)
        if causal:mask.masked_fill_(torch.arange(klen,device='cuda')[None,:]>torch.arange(qlen,device='cuda')[:,None],torch.finfo(q.dtype).min)
        base=qwen.eager_attention_forward(type('M',(),{'num_key_value_groups':1,'training':False})(),q,k,v,mask,
                                         scaling=1/math.sqrt(256),dropout=0.)[0].transpose(1,2)
        start=time.monotonic_ns()
        with sdpa_kernel(SDPBackend.EFFICIENT_ATTENTION):
            actual=torch.nn.functional.scaled_dot_product_attention(q,k,v,attn_mask=None,is_causal=causal,
                                                                    scale=1/math.sqrt(256),dropout_p=0.)
            changed=v.clone()
            changed[:,:,-16:]+=100
            perturbed=torch.nn.functional.scaled_dot_product_attention(q,k,changed,attn_mask=None,is_causal=causal,
                                                                       scale=1/math.sqrt(256),dropout_p=0.)
        torch.cuda.synchronize()
        delta=(actual-base).float()
        first=max(1,qlen//2)
        result=dict(query=qlen,key=klen,backend='EFFICIENT_ATTENTION only; no math fallback',
                    max_abs_error=delta.abs().max().item(),rms_error=delta.square().mean().sqrt().item(),
                    reference_rms=base.float().square().mean().sqrt().item(),
                    changed_tail_first_half_max=(actual[:,:,:first]-perturbed[:,:,:first]).abs().max().item(),
                    seconds=(time.monotonic_ns()-start)/1e9,
                    output_sha256=sha256(actual.cpu().numpy().tobytes()).hexdigest())
        if causal:assert result['changed_tail_first_half_max']==0
        print(json.dumps(result),flush=True)
        results.append(result)
(out/'summary.json').write_text(json.dumps(results,indent=2))
