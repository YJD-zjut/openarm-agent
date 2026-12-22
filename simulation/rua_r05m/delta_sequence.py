"""Optional isolated temporal delegation to the original Torch delta kernel.

Transformers Apache-2.0 kernel with its existing initial_state/output_final_state
API; no new delta-rule math, token truncation or whole-model prefill splitting.
Monitor adapter carries each original kernel's recurrent state to the next part.
The complete convolution, image encoding, positions, mask, KV and generation
remain with the original model. This module is not enabled by normal workers.
"""
import hashlib
import inspect
from pathlib import Path
from rua_r05m.hybrid_prefill import EXPECTED_SOURCE


def delegated(kernel, tokens=512):
    if not isinstance(tokens,int) or isinstance(tokens,bool) or tokens<1:
        raise ValueError('positive processing granularity required')
    if kernel.__name__ != 'torch_chunk_gated_delta_rule':
        raise ValueError('only verified original Torch fallback, not fused kernels')
    if hashlib.sha256(Path(inspect.getsourcefile(kernel)).read_bytes()).hexdigest()!=EXPECTED_SOURCE:
        raise ValueError('different installed source')

    def run(query,key,value,g,beta,chunk_size=64,initial_state=None,
            output_final_state=False,use_qk_l2norm_in_kernel=False):
        import torch
        length=query.shape[1]
        if length<=tokens:
            return kernel(query,key,value,g,beta,chunk_size=chunk_size,
                initial_state=initial_state,output_final_state=output_final_state,
                use_qk_l2norm_in_kernel=use_qk_l2norm_in_kernel)
        result=[];state=initial_state
        for start in range(0,length,tokens):
            end=min(start+tokens,length)
            part,state=kernel(query[:,start:end],key[:,start:end],value[:,start:end],
                g[:,start:end],beta[:,start:end],chunk_size=chunk_size,
                initial_state=state,output_final_state=True,
                use_qk_l2norm_in_kernel=use_qk_l2norm_in_kernel)
            result.append(part)
        return torch.cat(result,dim=1),state if output_final_state else None
    return run
