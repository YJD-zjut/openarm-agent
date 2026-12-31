"""Isolated Qwen3.5 unfused gate experiment. No attention, cache or token changes."""
from contextlib import contextmanager
import functools
import hashlib
import inspect
from pathlib import Path


# The audited Transformers 5.3.0 local source, also pinned by the delta adapter.
SOURCE = '0e7410f5251e5c324a5628c5340ee3551f7a6a505ce398569fcc3b5f3ac07f7a'
ROWS = 16384  # 512 tokens x 32 heads on this model; no sequence length limit.


def row_call(original, rows, counters):
    """Delegate every complete feature vector to the original row-local module."""
    if type(rows) is not int or rows <= 0:
        raise ValueError('positive tile size required')

    @functools.wraps(original)
    def forward(hidden_states, gate=None):
        import torch
        x = hidden_states
        if (torch.is_grad_enabled() or x.ndim != 2 or gate is None or gate.shape != x.shape
                or x.shape[0] <= rows):
            return original(x, gate)
        counters['calls'] += 1
        result = None
        for start in range(0, x.shape[0], rows):
            stop = min(start + rows, x.shape[0])
            piece = original(x[start:stop], gate[start:stop])
            if result is None:
                result = piece.new_empty(x.shape)
            result[start:stop].copy_(piece)
            counters['rows'] += stop - start
            counters['tiles'] += 1
        return result
    return forward


@contextmanager
def tiled_gates(model, report, rows=ROWS):
    from transformers.models.qwen3_5.modeling_qwen3_5 import (
        Qwen3_5GatedDeltaNet, Qwen3_5RMSNormGated)
    source = Path(inspect.getsourcefile(Qwen3_5RMSNormGated))
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE:
        raise RuntimeError('unaudited Transformers file')
    gates = [m.norm for m in model.modules() if isinstance(m, Qwen3_5GatedDeltaNet)]
    if not gates or any(type(g) is not Qwen3_5RMSNormGated or g.training
                        or 'forward' in vars(g) for g in gates):
        raise RuntimeError('expected unmodified eval-mode Torch gates')
    counters = {'calls': 0, 'rows': 0, 'tiles': 0}
    report.update(layers=len(gates), row_tile=rows, counters=counters, source=SOURCE)
    patched = []
    try:
        for gate in gates:
            gate.forward = row_call(gate.forward, rows, counters)
            patched.append(gate)
        yield
    finally:
        for gate in patched:
            del gate.forward
        report['restored'] = all('forward' not in vars(gate) for gate in gates)


def probe():
    """GPU operator test in a separate process with no model or weights loaded."""
    import torch
    from transformers.models.qwen3_5.modeling_qwen3_5 import Qwen3_5RMSNormGated
    torch.manual_seed(8)
    op = Qwen3_5RMSNormGated(128).cuda().half().eval()
    counts = {'calls': 0, 'rows': 0, 'tiles': 0}
    candidate = row_call(op.forward, ROWS, counts)
    with torch.inference_mode():
        for n in (32, ROWS, ROWS+1, ROWS*2+17):
            x, z = torch.randn((n, 2, 128), device='cuda', dtype=torch.float16).unbind(1)
            reference = op(x, z)
            out = candidate(x, z)
            print(n, str(out.dtype), torch.equal(reference, out),
                  float((reference-out).abs().max()), flush=True)
            if out.dtype != reference.dtype or not torch.equal(out, reference):
                raise RuntimeError('gate row mismatch')
    assert counts == dict(calls=2, tiles=5, rows=3*ROWS+18)
    print(counts)


if __name__ == '__main__':
    probe()
