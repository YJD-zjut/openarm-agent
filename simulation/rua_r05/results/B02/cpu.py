"""B181 native CPU full-input diagnostic. Isolated process only."""
import sys,hashlib,json,time,resource
from pathlib import Path
import torch
from transformers import AutoProcessor,AutoModelForImageTextToText
from transformers.integrations import sdpa_attention
from probe import native,project,originals

def main():
    a=originals(Path(sys.argv[1]))
    dest=Path(sys.argv[2]); dest.mkdir(exist_ok=False)
    d=json.loads(a['42.request.json'])
    d['messages']=project(d['messages'])
    raw=json.dumps(d,ensure_ascii=False).encode()
    assert hashlib.sha256(raw).hexdigest()=='ba3e08fd9f1028eb9ca6e508f887a0582faa719d088e4690839c785e9b8bff5e'
    (dest/'request.json').write_bytes(raw)
    base=Path('../../../s9-local/4B').resolve()
    native.verify(base,native.models['4B'],False)
    proc=AutoProcessor.from_pretrained(base,local_files_only=True)
    sdpa_attention.use_gqa_in_sdpa=lambda mask,key:False
    start=time.monotonic()
    model=AutoModelForImageTextToText.from_pretrained(base,local_files_only=True,dtype=torch.float32,
        attn_implementation='sdpa',use_safetensors=True).eval()
    stops=native.boundaries(proc.tokenizer,model.generation_config.eos_token_id)
    x,template,n=native.inputs(proc,d)
    size=x.input_ids.shape[-1]
    print(size,n,torch.__version__,model.dtype,flush=True)
    def progress(name):
        def report(_,args,res):
            if len(args) and args[0].shape[1]>1:
                print(name,time.monotonic()-start,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)
        return report
    for name,layer in model.named_modules():
        if type(layer).__name__=='Qwen3_5DecoderLayer':layer.register_forward_hook(progress(name))
    with torch.inference_mode(), torch.nn.attention.sdpa_kernel(torch.nn.attention.SDPBackend.FLASH_ATTENTION):
        ids=model.generate(**x,do_sample=False,max_new_tokens=model.config.text_config.max_position_embeddings-size,
                use_cache=True,eos_token_id=list(stops))[0,size:].tolist()
    raw=proc.tokenizer.decode(ids,skip_special_tokens=False,clean_up_tokenization_spaces=False)
    report=dict(seconds=time.monotonic()-start,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                template=template,token_ids=ids,raw=raw,images=n,prompt_tokens=size,stop=stops.get(ids[-1],'length'))
    try:report['message']=native.parse_turn(raw,report['stop'],d['tools'])
    except ValueError as exc:report['error']=str(exc)
    (dest/'response.json').write_text(json.dumps(report,ensure_ascii=False))
    print(len(ids),report['seconds'],report.get('error'),flush=True)
if __name__=='__main__':main()
