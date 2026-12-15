"""Offline engineering positive control. No task labels, no autonomous policy."""
import argparse
import json
import time
import resource
from pathlib import Path
from s9 import models,verify,here


def run(args):
    import torch,transformers,peft
    from PIL import Image
    from transformers import AutoModelForImageTextToText,AutoProcessor
    from peft import LoraConfig,get_peft_model,PeftModel
    import torch.nn.functional as F
    path=args.path
    if args.device=='cuda':
        from egl import check
        check()
        if torch.cuda.get_device_capability(0)!=(7,0):
            raise RuntimeError("Volta only")
    dtype=torch.float16 if args.device=='cuda' else torch.bfloat16
    torch.manual_seed(19)
    print(torch.__version__,transformers.__version__,peft.__version__,str(dtype),flush=True)
    start=time.monotonic()
    proc=AutoProcessor.from_pretrained(path,local_files_only=True)
    base=AutoModelForImageTextToText.from_pretrained(path,local_files_only=True,
        dtype=dtype,attn_implementation="eager",use_safetensors=True,
        device_map={"":args.device})
    base.eval()
    pics=[Image.open(here/'desktop'/('1810_10_'+c+'.png')).convert('RGB') for c in ('agentview','robot0_eye_in_hand')]
    messages=[dict(role='user',content=[dict(type='image'),dict(type='image'),
        dict(type='text',text='How many images are provided? Reply with a single digit.')])]
    prompt=proc.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False)
    x=proc(text=[prompt],images=pics,return_tensors='pt').to(args.device)
    x['pixel_values']=x['pixel_values'].to(dtype)
    label=proc.tokenizer.encode('2',add_special_tokens=False)
    assert len(label)==1 and len(x['image_grid_thw'])==2
    def logits(net):
        y=net(**x,use_cache=False,logits_to_keep=1).logits[0,-1].float()
        if not torch.isfinite(y).all():raise RuntimeError('nonfinite logits')
        return y
    with torch.no_grad(): initial=logits(base)
    print('loaded',time.monotonic()-start,'tokens',x.input_ids.shape[-1],'top1',initial.argmax().item(),flush=True)
    dst=args.output
    if args.stage=='step':
        dst.mkdir(exist_ok=False)
        layers=[n for n,_ in base.named_modules() if n.endswith('self_attn.q_proj') and 'language_model' in n]
        assert layers
        targets=[layers[-1],layers[-1].replace('q_proj','v_proj')]
        net=get_peft_model(base,LoraConfig(r=4,lora_alpha=8,target_modules=targets,lora_dropout=0.,bias='none'))
        net.train()
        p=[v for v in net.parameters() if v.requires_grad]
        assert p and all(t.dtype==torch.float32 for t in p)
        orig=[v.detach().clone() for v in p]
        opt=torch.optim.AdamW(p,lr=1e-4,weight_decay=0.)
        loss=F.cross_entropy(logits(net)[None],torch.tensor(label,device=args.device))
        loss.backward()
        norm=torch.nn.utils.clip_grad_norm_(p,1.,error_if_nonfinite=True)
        opt.step()
        delta=max(float((v-o).detach().abs().max()) for v,o in zip(p,orig))
        assert delta>0 and norm.item()>0
        net.eval()
        with torch.no_grad(): after=logits(net)
        net.save_pretrained(dst)
        torch.save(after.cpu(),dst/'reference.pt')
        print('parameters',sum(v.numel() for v in p),'loss',loss.item(),'grad',norm.item(),
              'weight_delta',delta,'logit_delta',float((after-initial).abs().max()))
    else:
        net=PeftModel.from_pretrained(base,dst,local_files_only=True).eval()
        with torch.no_grad(): after=logits(net).cpu()
        ref=torch.load(dst/'reference.pt',map_location='cpu',weights_only=True)
        print('max_reload_delta',float((ref-after).abs().max()))
        torch.testing.assert_close(after,ref,rtol=0,atol=0)
    print('seconds',time.monotonic()-start,'max_rss_kib',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          'peak_cuda_bytes',torch.cuda.max_memory_allocated() if args.device=='cuda' else None)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('key',choices=models)
    ap.add_argument('path',type=Path)
    ap.add_argument('device',choices=['cpu','cuda'])
    ap.add_argument('stage',choices=['step','reload'])
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    verify(args.path,models[args.key],False)
    run(args)
