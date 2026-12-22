"""CPU synthetic differential check, no pretrained model/robot inference."""
import hashlib
import inspect
import json
import os
from pathlib import Path
from types import MethodType

import torch
import transformers
from transformers.models.qwen3_5.configuration_qwen3_5 import Qwen3_5TextConfig
from transformers.models.qwen3_5.modeling_qwen3_5 import Qwen3_5DynamicCache, Qwen3_5GatedDeltaNet
from rua_r05m.hybrid_prefill import candidate_forward


def main():
    torch.set_num_threads(2)
    adapted = candidate_forward()
    rows = []
    cases = [(731, 1, 1, 4, [64, 64]), (17, 2, 2, 4, [3, 1, 29, 2, 31, 62]),
             (31, 1, 2, 4, [1, 1, 1, 2, 3, 7, 14, 99]),
             (41, 1, 1, 1, [7, 25, 32, 64])]
    for seed, batch, heads, kernel, chunks in cases:
        torch.manual_seed(seed)
        cfg = Qwen3_5TextConfig(hidden_size=32, intermediate_size=64, num_hidden_layers=2,
            layer_types=['linear_attention', 'full_attention'], num_attention_heads=2,
            num_key_value_heads=1, head_dim=16, linear_num_key_heads=1,
            linear_num_value_heads=heads, linear_key_head_dim=8,
            linear_value_head_dim=8, linear_conv_kernel_dim=kernel)
        layer = Qwen3_5GatedDeltaNet(cfg, 0).eval()
        x = torch.randn(batch, sum(chunks), 32)
        def partition():
            cache = Qwen3_5DynamicCache(cfg)
            outputs = []
            offset = 0
            for length in chunks:
                outputs.append(layer(x[:, offset:offset + length], cache_params=cache,
                    cache_position=torch.arange(offset, offset + length)))
                offset += length
            return torch.cat(outputs, dim=1), cache
        source_path = Path(inspect.getsourcefile(Qwen3_5GatedDeltaNet))
        original_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
        with torch.inference_mode():
            full_cache = Qwen3_5DynamicCache(cfg)
            full = layer(x, cache_params=full_cache, cache_position=torch.arange(x.shape[1]))
            old, _ = partition()
            layer.forward = MethodType(adapted, layer)
            new, cache = partition()
            next_x = torch.randn(batch, 1, 32)
            next_full = layer(next_x, cache_params=full_cache, cache_position=torch.tensor([x.shape[1]]))
            next_split = layer(next_x, cache_params=cache, cache_position=torch.tensor([x.shape[1]]))
        row = dict(seed=seed, batch=batch, value_heads=heads, kernel=kernel, chunks=chunks,
            native_split_max_abs=float((old-full).abs().max()),
            adapted_split_max_abs=float((new-full).abs().max()),
            adapted_allclose=bool(torch.allclose(new,full,rtol=1e-4,atol=1e-5)),
            next_token_max_abs=float((next_full-next_split).abs().max()),
            next_token_allclose=bool(torch.allclose(next_full,next_split,rtol=1e-4,atol=1e-5)))
        assert row['adapted_allclose'] and row['next_token_allclose'], row
        assert hashlib.sha256(source_path.read_bytes()).hexdigest() == original_hash
        rows.append(row)
    out = Path(os.environ['R04_OUTPUT'])
    result = dict(cases=rows, transformers=transformers.__version__, torch=torch.__version__,
        installed_source_sha256=original_hash, installed_file_unchanged=True,
        pretrained_generations=0, physics_steps=0,
        scope='Isolated CPU FP32 random linear layer only; exact original counterexample plus short/nonuniform chunks, grouped heads, batch2, kernel1 and subsequent decode. No multimodal/full-model/generation/FP16/memory or task-benefit claim; not default adopted.')
    (out/'audit.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(rows,indent=2),flush=True)


if __name__ == '__main__':
    main()
