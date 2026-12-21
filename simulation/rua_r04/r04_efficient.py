"""V100 adaptation of installed Transformers SDPA, retaining native masking and cache.
Original attention and KV repetition remain in Apache-2.0 Transformers/PyTorch.
No positions, context tokens, model outputs or physical permissions are altered.
"""
import torch
from torch.nn.attention import SDPBackend,sdpa_kernel
from transformers.integrations import sdpa_attention
from transformers.models.qwen3_5 import modeling_qwen3_5 as qwen


def install():
    original=sdpa_attention.sdpa_attention_forward
    # Torch 2.5 GQA supports math/Flash, while this V100 needs efficient attention.
    # Use the library's own explicit KV repetition path instead of enable_gqa=True.
    sdpa_attention.use_gqa_in_sdpa=lambda attention_mask,key:False

    def efficient(module,*args,**kwargs):
        if not isinstance(module,qwen.Qwen3_5Attention):
            return original(module,*args,**kwargs)
        if module.training or torch.is_grad_enabled() or kwargs.get('output_attentions'):
            raise ValueError('unregistered inference attention mode')
        with sdpa_kernel(SDPBackend.EFFICIENT_ATTENTION):
            return original(module,*args,**kwargs)

    qwen.ALL_ATTENTION_FUNCTIONS.register('sdpa',efficient)
