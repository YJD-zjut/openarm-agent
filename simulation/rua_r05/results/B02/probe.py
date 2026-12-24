"""Offline only. Run via local.sh from simulation with management archive and empty output."""
import sys,hashlib,tarfile,json,time,resource
from pathlib import Path
import native21 as native
from rua_r05.snapshot_context import project
def originals(archive):
    assert hashlib.sha256(archive.read_bytes()).hexdigest()=='3cb32fe40f13057a5b67e9d84ef0f0c133656143d81dd935b6136641d76fc977'
    with tarfile.open(archive) as t:
        return {Path(m.name).name:t.extractfile(m).read() for m in t if m.isfile()}

def main():
    import torch,transformers
    from transformers import AutoProcessor,AutoModelForImageTextToText
    base=Path('../../../s9-local/4B').resolve()
    target=Path(sys.argv[2]); target.mkdir(exist_ok=False)
    a=originals(Path(sys.argv[1]))
    native.verify(base,native.models['4B'],False)
    proc=AutoProcessor.from_pretrained(base,local_files_only=True)
    print(torch.__version__,transformers.__version__,native.models['4B']['revision'],flush=True)
    model=AutoModelForImageTextToText.from_pretrained(base,local_files_only=True,dtype=torch.bfloat16,
        attn_implementation='sdpa',use_safetensors=True).eval()
    stops=native.boundaries(proc.tokenizer,model.generation_config.eos_token_id)
    for tag,i,adapt in [('B178',42,True),('B179',18,False),('B180',18,True)]:
        d=json.loads(a[str(i)+'.request.json'])
        if adapt:d['messages']=project(d['messages'])
        (target/(tag+'.request.json')).write_text(json.dumps(d,ensure_ascii=False))
        t=time.monotonic()
        x,template,n=native.inputs(proc,d)
        size=x.input_ids.shape[-1]
        print(tag,size,n,flush=True)
        x['pixel_values']=x['pixel_values'].to(torch.bfloat16)
        with torch.inference_mode():
            ids=model.generate(**x,do_sample=False,max_new_tokens=model.config.text_config.max_position_embeddings-size,
                use_cache=True,eos_token_id=list(stops))[0,size:].tolist()
        raw=proc.tokenizer.decode(ids,skip_special_tokens=False,clean_up_tokenization_spaces=False)
        result=dict(seconds=time.monotonic()-t,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    template=template,token_ids=ids,raw=raw,images=n,prompt_tokens=size,stop=stops.get(ids[-1],'length'))
        try: result['message']=native.parse_turn(raw,result['stop'],d['tools'])
        except ValueError as exc:result['error']=str(exc)
        (target/(tag+'.response.json')).write_text(json.dumps(result,ensure_ascii=False))
        print(tag,len(ids),result['seconds'],result.get('error'),flush=True)
        if 'error' in result:raise ValueError(result['error'])
if __name__=='__main__':main()
