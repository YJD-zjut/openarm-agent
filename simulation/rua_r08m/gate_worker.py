"""Use only with the fixed deployed S40 worker stack; one writer per service."""
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from rua_r05m import delta_sequence_worker as delta
from rua_r08m.gate_rows import tiled_gates


def turn(request, index, native, processor, model, device, dtype, stops, capacity):
    import torch
    root = Path(os.environ['R05_PROGRESS_ROOT']).parent
    identity = request['_monitor']
    file = root / (identity['request_id'] + '.prefill.json')
    mode = os.environ['R08_PREFILL']
    if mode not in ('gate', 'allocator'):
        raise ValueError(mode)
    record = dict(identity=identity, mode=mode, allocator=os.getenv('PYTORCH_CUDA_ALLOC_CONF'),
                  torch=torch.__version__, gate={})

    def snapshot():
        record['wall_ns'] = time.time_ns()
        tmp = file.with_suffix('.part')
        tmp.write_text(json.dumps(record, indent=2))
        tmp.replace(file)

    class InputTrace:
        def __getattr__(self, name):
            return getattr(native, name)

        def inputs(self, *args, **kwargs):
            x, template, images = native.inputs(*args, **kwargs)
            record.update(template_sha256=hashlib.sha256(template.encode()).hexdigest(),
                          images=images, prompt_length=int(x.input_ids.shape[-1]),
                          ids_sha256=hashlib.sha256(x.input_ids.numpy().tobytes()).hexdigest())
            snapshot()
            return x, template, images

    scope = tiled_gates(model, record['gate']) if mode == 'gate' else nullcontext()
    try:
        with scope:
            return delta.turn(request, index, InputTrace(), processor, model, device, dtype, stops, capacity)
    finally:
        try:
            segments = torch.cuda.memory_snapshot()
            record['segments'] = len(segments)
            record['expandable'] = [s.get('is_expandable') for s in segments]
        except Exception as error:
            record['snapshot_error'] = type(error).__name__
        snapshot()


if __name__ == '__main__':
    delta.worker.base.turn = turn
    delta.worker.base.main(Path(sys.argv[1]), sys.argv[2])
