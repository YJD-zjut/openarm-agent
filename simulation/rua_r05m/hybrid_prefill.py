"""Isolated compatibility candidate; never installed or enabled by default.

Reuses Transformers Apache-2.0 implementation. The upstream newer implementation
prepends cached convolution context and passes recurrent state to chunked delta:
https://github.com/huggingface/transformers/blob/6829bfa6a398c5c0cfab26a4f652586c2a2641c2/src/transformers/models/qwen3_5/modeling_qwen3_5.py

Monitor adaptation: narrowly translate those semantics to the installed 5.3.0
cache API. No weight, mask, position, attention or generation-budget changes.
Single-layer differential evidence is required; this alone does NOT establish
multimodal/generation compatibility, memory improvement, or task benefit.
"""
import hashlib
import inspect
from pathlib import Path
import textwrap

EXPECTED_SOURCE = '0e7410f5251e5c324a5628c5340ee3551f7a6a505ce398569fcc3b5f3ac07f7a'


def candidate_forward():
    from transformers.models.qwen3_5 import modeling_qwen3_5 as impl
    original = impl.Qwen3_5GatedDeltaNet.forward
    if hashlib.sha256(Path(inspect.getsourcefile(original)).read_bytes()).hexdigest() != EXPECTED_SOURCE:
        raise ValueError('different installed source; do not apply unverified adaptation')
    source = textwrap.dedent(inspect.getsource(original))
    changes = [
        ('    # getting projected states from cache if it exists\n',
         '    chunk_has_state = (cache_params is not None and cache_params.has_previous_state and cache_position is not None)\n'
         '    # getting projected states from cache if it exists\n'),
        ('    else:\n        if cache_params is not None:\n            conv_state = F.pad(mixed_qkv,',
         '    else:\n        if chunk_has_state:\n'
         '            mixed_qkv = torch.cat((conv_state[:, :, -(self.conv_kernel_size - 1):], mixed_qkv), dim=-1) if self.conv_kernel_size > 1 else mixed_qkv\n'
         '        if cache_params is not None:\n            conv_state = F.pad(mixed_qkv,'),
        ('mixed_qkv = F.silu(self.conv1d(mixed_qkv)[:, :, :seq_len])',
         'mixed_qkv = F.silu(self.conv1d(mixed_qkv)[:, :, :mixed_qkv.shape[-1]])'),
        ('    mixed_qkv = mixed_qkv.transpose(1, 2)\n    query, key, value',
         '    mixed_qkv = mixed_qkv[:, :, -seq_len:]\n'
         '    mixed_qkv = mixed_qkv.transpose(1, 2)\n    query, key, value'),
        ('            initial_state=None,',
         '            initial_state=recurrent_state if chunk_has_state else None,'),
    ]
    for old, new in changes:
        if source.count(old) != 1:
            raise ValueError('unexpected original implementation; no partial adaptation')
        source = source.replace(old, new)
    namespace = dict(vars(impl))
    exec(compile(source, '<Monitor isolated hybrid prefill candidate>', 'exec'), namespace)
    return namespace['forward']
