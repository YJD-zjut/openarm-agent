"""Isolated R03-G worker for inference_bridge. No fall-back to legacy capacity."""
import json
import os
import sys
import time
from pathlib import Path

PROFILE = 'openarm-g-native'


def capacity(net, processor, verified):
    # Site capacity must come from a validated deployment, not the agent request.
    text = getattr(net.config, 'text_config', net.config)
    bounds = [verified, text.max_position_embeddings]
    size = getattr(processor.tokenizer, 'model_max_length', None)
    if size is not None:
        bounds.append(size)
    if any(type(k) is not int or k <= 0 for k in bounds):
        raise ValueError('invalid capacity')
    return min(bounds)


class Progress:
    """Transformers LogitsProcessor protocol. Observe length only; no stop or score change."""
    def __init__(self,turn,length):
        self.turn,self.length=turn,length
    def __call__(self,input_ids,scores):
        generated=input_ids.shape[-1]-self.length
        if generated%256==0:
            print('generation',self.turn,self.length,generated,time.monotonic_ns(),file=sys.stderr,flush=True)
        return scores


def turn(d, i, native, proc, net, device, dtype, stops, cap):
    thinking=os.environ.get('R04_THINKING','0')=='1'
    result = dict(profile=PROFILE, capacity=cap, model='Qwen3.5-4B',thinking_mode=thinking)
    if d.get('profile') != PROFILE or 'max_tokens' in d or d.get('model') != 'qwen4':
        return dict(result, error='configuration_error')
    x, template, images = native.inputs(proc, d)
    length = int(x.input_ids.shape[-1])
    room = cap - length
    result.update(template=template, images=images, prompt_tokens=length, available_tokens=room)
    if room <= 0:
        return dict(result, error='context_limit')
    x = x.to(device)
    if images:
        x['pixel_values'] = x['pixel_values'].to(dtype)
    from r04_thinking import end_ids,parse,parse_answer
    effective_stops={k:stops[k] for k in end_ids(stops)}
    meter=dict(logits_processor=[Progress(i,length)]) if os.getenv("R04_PROGRESS")=="1" else {}
    ids = net.generate(**x, **meter, do_sample=False, max_new_tokens=room, use_cache=True,
                       eos_token_id=list(effective_stops))[0, length:].tolist()
    result.update(token_ids=ids, usage=dict(prompt_tokens=length, completion_tokens=len(ids),
                                           total_tokens=length+len(ids)))
    if not ids or len(ids)>room or any(t in effective_stops for t in ids[:-1]):
        return dict(result, error='format_error')
    stop = effective_stops.get(ids[-1], 'length')
    decode = proc.tokenizer.decode
    raw = decode(ids, skip_special_tokens=False, clean_up_tokenization_spaces=False)
    text = decode(ids, skip_special_tokens=True, clean_up_tokenization_spaces=False)
    result.update(stop=stop, raw=text, raw_with_special=raw)
    if stop == 'length':
        return dict(result, error='generation_truncated')
    try:
        if thinking:
            msg=parse(decode(ids[:-1],skip_special_tokens=False,clean_up_tokenization_spaces=False),stop,d['tools'],native)
        else:
            msg = parse_answer(decode(ids[:-1],skip_special_tokens=False,clean_up_tokenization_spaces=False),d['tools'],native)
        for j, call in enumerate(msg.get('tool_calls', [])):
            call['id'] = f'native_{i}_{j}'
        result['choices'] = [dict(message=msg, finish_reason='tool_calls' if msg.get('tool_calls') else 'stop')]
    except (ValueError, KeyError, TypeError) as exc:
        result.update(error='format_error', reason=str(exc))
    return result


def main(path, device):
    channel = sys.stdout
    sys.stdout = sys.stderr
    import torch
    import transformers
    from query_tiles import tiled, qwen
    import native_boolean_worker
    native = native_boolean_worker.native
    feedback=os.environ.get('RUA_ARGUMENT_FEEDBACK')=='1'
    if feedback and (not hasattr(native_boolean_worker,'parse_for_feedback') or
                     Path(native_boolean_worker.__file__).resolve().parent!=Path(__file__).resolve().parent):
        raise RuntimeError('unexpected native feedback worker')
    from egl import check
    verified = int(os.environ['RUA_VERIFIED_CONTEXT'])
    native.verify(path, native.models['4B'], False)
    check()
    if device != 'cuda' or torch.cuda.device_count()!=1 or torch.cuda.get_device_capability()!=(7,0):
        raise RuntimeError('unexpected deployment')
    qwen.eager_attention_forward = tiled
    if os.environ.get('R04_ATTN')=='efficient':
        from r04_efficient import install
        install()
    proc = transformers.AutoProcessor.from_pretrained(path, local_files_only=True)
    thinking=os.environ.get('R04_THINKING','0')=='1'
    if thinking:
        from r04_thinking import Processor
        proc=Processor(proc)
    dtype = torch.float16
    net = transformers.AutoModelForImageTextToText.from_pretrained(
        path, local_files_only=True, dtype=dtype, attn_implementation='sdpa' if os.environ.get('R04_ATTN')=='efficient' else os.environ.get('R04_ATTN','eager'),
        use_safetensors=True, device_map={'':device}).eval()
    cap = capacity(net, proc, verified)
    if os.environ.get('R04_ATTN','eager') not in ('eager','sdpa','efficient'):
        raise ValueError('unregistered attention backend')
    stops = native.boundaries(proc.tokenizer, net.generation_config.eos_token_id)
    print(json.dumps(dict(ready=True, argument_feedback=feedback, echo_id=True, profile=PROFILE, capacity=cap, verified=verified,thinking_mode=thinking,
                          revision=native.models['4B']['revision'], stops=stops,
                          torch=torch.__version__, transformers=transformers.__version__)),
          file=channel, flush=True)
    for i, line in enumerate(sys.stdin):
        request = None
        t = time.monotonic()
        try:
            with torch.inference_mode():
                request = json.loads(line)
                result = turn(request, i, native, proc, net, device, dtype, stops, cap)
        except Exception as exc:
            from r04_failure import failed_turn
            record = failed_turn(request,exc,revision=native.models['4B']['revision'],
                                 capacity=cap,thinking=thinking,profile=PROFILE,
                                 oom=isinstance(exc,torch.cuda.OutOfMemoryError))
            print(json.dumps(record), file=channel, flush=True)
            raise
        if 'client_request_id' in request:
            result.update(client_request_id=request['client_request_id'], revision=native.models['4B']['revision'])
        result.update(seconds=time.monotonic()-t, peak_bytes=torch.cuda.max_memory_allocated(),
                      attention_backend=os.environ.get('R04_ATTN','eager'))
        print(json.dumps(result, allow_nan=False), file=channel, flush=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]), sys.argv[2])
