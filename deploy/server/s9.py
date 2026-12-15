"""Offline S9 pilot. Never connects to a robot or dispatches generated text."""
import argparse,hashlib,json,os,time
from pathlib import Path

here=Path(__file__).resolve().parent
models=json.loads((here/'qwen35.json').read_text())


def verify(path,spec,metadata):
    wanted=spec['files']
    index=json.loads((path/'model.safetensors.index.json').read_text())
    if set(index['weight_map'].values())!={n for n in wanted if n.endswith('.safetensors')}:
        raise ValueError('unexpected shard layout')
    for name,digest in wanted.items():
        if metadata and name.endswith('.safetensors'):
            continue
        f=path/name
        if f.resolve().parent!=path.resolve():
            raise ValueError('model file outside directory')
        h=hashlib.sha256()
        with f.open('rb') as stream:
            for block in iter(lambda:stream.read(4<<20),b''):
                h.update(block)
        if h.hexdigest()!=digest:
            raise ValueError(name)
    print(spec['repo'],spec['revision'],'metadata only' if metadata else 'all files verified',flush=True)


def smoke(path):
    from egl import check
    check()
    import torch, transformers as hf
    from PIL import Image
    if torch.cuda.device_count()!=1 or torch.cuda.get_device_capability()!=(7,0):
        raise RuntimeError('expected one Volta GPU')
    start=time.perf_counter()
    proc=hf.AutoProcessor.from_pretrained(path,local_files_only=True)
    model=hf.AutoModelForImageTextToText.from_pretrained(path,local_files_only=True,
        dtype=torch.float16,attn_implementation='eager',use_safetensors=True).eval().to('cuda:0')
    torch.cuda.synchronize()
    print(torch.__version__,hf.__version__,model.dtype,'load_s',time.perf_counter()-start,flush=True)
    pics=[Image.open(here/'desktop'/('1810_10_'+cam+'.png')).convert('RGB')
          for cam in ('agentview','robot0_eye_in_hand')]
    for n in (1,2):
        msg=[dict(role='user',content=[{'type':'image'} for _ in range(n)]+[
            dict(type='text',text='Describe the visible gripper and objects briefly. State uncertainty.')])]
        prompt=proc.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
        x=proc(text=[prompt],images=pics[:n],return_tensors='pt').to('cuda:0')
        x['pixel_values']=x['pixel_values'].half()
        length=x.input_ids.shape[1]
        torch.cuda.synchronize()
        t=time.perf_counter()
        with torch.inference_mode():
            out=model.generate(**x,max_new_tokens=64,do_sample=False,return_dict_in_generate=True,output_scores=True)
        torch.cuda.synchronize()
        if not out.scores or any(torch.isnan(z).any() or torch.isposinf(z).any() or not torch.isfinite(z).any() for z in out.scores):
            raise RuntimeError('invalid scores')
        print(json.dumps(dict(images=n,seconds=time.perf_counter()-t,input_tokens=length,
             generated=len(out.scores),peak_bytes=torch.cuda.max_memory_allocated(),
             text=proc.decode(out.sequences[0,length:],skip_special_tokens=True))),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('model',choices=models)
    p.add_argument('path',type=Path)
    p.add_argument('mode',choices=['metadata','verify','smoke'])
    a=p.parse_args()
    verify(a.path,models[a.model],a.mode=='metadata')
    if a.mode=='smoke':
        smoke(a.path)
