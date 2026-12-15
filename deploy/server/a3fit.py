"""Offline native SFT. Only the actual chosen box receives gradient."""
import json,sys,re,time
from pathlib import Path
from native21 import inputs,parse_turn,verify,models
from a3data import read,digest

def sample(proc,d,r):
    x,prompt,n=inputs(proc,d)
    assert n and prompt==r['template'] and r['stop']=='</tool_call>'
    tok=proc.tokenizer
    ids=r['token_ids']
    raw=tok.decode(ids,skip_special_tokens=False,clean_up_tokenization_spaces=False)
    assert raw==r['raw_with_special']
    fn=parse_turn(raw,r['stop'],d['tools'])['tool_calls'][0]['function']
    assert fn==r['choices'][0]['message']['tool_calls'][0]['function'] and fn['name']=='locate_object'
    m=re.search(r'<parameter=box>\s*(\[[^]]+\])\s*</parameter>',raw)
    assert m and json.loads(m[1])==json.loads(fn['arguments'])['box']
    enc=tok(raw,add_special_tokens=False,return_offsets_mapping=True)
    assert enc.input_ids==ids
    mask=[v if a<m.end(1) and b>m.start(1) else -100 for v,(a,b) in zip(ids,enc.offset_mapping)]
    assert any(v>=0 for v in mask)
    return x,ids,mask

def fit(path,root,mode,out):
    import torch
    from transformers import AutoProcessor,AutoModelForImageTextToText
    from peft import LoraConfig,get_peft_model
    from egl import check
    check();verify(path,models['4B'],False)
    assert torch.cuda.device_count()==1 and torch.cuda.get_device_capability()==(7,0)
    torch.manual_seed(19)
    rows=[d for d in read(root/'labels.json') if d['eligible'] and (mode=='local' or d['strict'])]
    assert mode in ('local','success') and len({(int(r['key'][1:])-40)//2 for r in rows})>=2,'insufficient independent positives'
    print('selected',mode,[r['key'] for r in rows],flush=True)
    proc=AutoProcessor.from_pretrained(path,local_files_only=True)
    base=AutoModelForImageTextToText.from_pretrained(path,local_files_only=True,dtype=torch.float16,attn_implementation='eager',use_safetensors=True,device_map={'':'cuda'})
    layers=[n for n,_ in base.named_modules() if n.endswith('self_attn.q_proj') and 'language_model' in n]
    assert layers
    net=get_peft_model(base,LoraConfig(r=4,lora_alpha=8,target_modules=[layers[-1],layers[-1].replace('q_proj','v_proj')],lora_dropout=0.,bias='none'))
    net.train()
    params=[p for p in net.parameters() if p.requires_grad]
    assert params and all(p.dtype==torch.float32 for p in params)
    opt=torch.optim.AdamW(params,lr=1e-4,weight_decay=0.)
    for step in range(16):
        t=time.monotonic()
        row=rows[step%len(rows)]
        assert row['source']=='collect' and row['split']=='collect'
        p=root/'a21/simulation/runs'/row['run']
        def get(k):
            f=p/f"{row['turn']}.{k}.json"
            assert digest(f)==row[k]
            return read(f)
        x,ids,mask=sample(proc,get('request'),get('response'))
        x=x.to('cuda')
        x['pixel_values']=x['pixel_values'].half()
        x['input_ids']=torch.cat([x.input_ids,x.input_ids.new_tensor([ids[:-1]])],1)
        for k in ('attention_mask','token_type_ids','mm_token_type_ids'):
            if k in x:x[k]=torch.cat([x[k],x[k].new_full((1,len(ids)-1),int(k=='attention_mask'))],1)
        opt.zero_grad(set_to_none=True)
        logits=net(**x,use_cache=False,logits_to_keep=len(ids)).logits[0].float()
        loss=torch.nn.functional.cross_entropy(logits,torch.tensor(mask,device='cuda'))
        loss.backward()
        norm=torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True)
        assert norm.item()>0
        opt.step()
        print(step,row['key'],loss.item(),norm.item(),time.monotonic()-t,torch.cuda.max_memory_allocated(),flush=True)
    net.save_pretrained(out/'adapter',safe_serialization=True)
if __name__=='__main__':fit(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],Path(sys.argv[4]))
