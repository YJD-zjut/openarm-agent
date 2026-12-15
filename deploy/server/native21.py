"""Offline Qwen3.5 native XML tools. One JSON line per turn on private pipes."""
import base64,copy,io,json,re,sys,time
from pathlib import Path
from s9 import verify,models

def parse(text,tools):
    if not re.search(r'</?(?:tool_call|function|parameter)',text):
        if not text.strip():raise ValueError('empty')
        return dict(role='assistant',content=text)
    m=re.fullmatch(r'(.*?)<tool_call>\s*<function=(\w+)>(.*?)</function>\s*</tool_call>\s*',text,re.S)
    if not m or '<tool_call' in m[1]:raise ValueError('bad/multiple call')
    name=m[2]
    schema={t['function']['name']:t['function']['parameters'] for t in tools}[name]
    rest=m[3].strip();args={}
    while rest:
        q=re.match(r'<parameter=(\w+)>(.*?)</parameter>',rest,re.S)
        if not q or q[1] in args:raise ValueError('bad parameter')
        key=q[1];v=q[2].strip()
        args[key]=v if schema['properties'][key].get('type')=='string' else json.loads(v)
        rest=rest[q.end():].strip()
    if set(schema.get('required',[]))-args.keys():raise ValueError('missing')
    return dict(role='assistant',content=m[1].strip(),tool_calls=[dict(type='function',function=dict(name=name,arguments=json.dumps(args,ensure_ascii=False,allow_nan=False)))])

def inputs(proc,d):
    from PIL import Image
    msgs=copy.deepcopy(d['messages']);pics=[]
    for msg in msgs:
        for tc in msg.get('tool_calls',[]):
            fn=tc['function'];fn['arguments']=json.loads(fn['arguments'])
        if isinstance(msg.get('content'),list):
            for item in msg['content']:
                if item['type']=='image_url':
                    url=item['image_url']['url']
                    assert url.startswith('data:image/png;base64,')
                    pics.append(Image.open(io.BytesIO(base64.b64decode(url.split(',',1)[1],validate=True))).convert('RGB'))
                    item.clear();item.update(type='image')
    prompt=proc.apply_chat_template(msgs,tools=d['tools'],tokenize=False,add_generation_prompt=True,enable_thinking=False)
    x=proc(text=[prompt],images=pics or None,return_tensors='pt')
    assert len(x.get('image_grid_thw',[]))==len(pics)
    return x,prompt,len(pics)

def main(path,device):
    channel=sys.stdout;sys.stdout=sys.stderr
    import torch,transformers
    from transformers import AutoModelForImageTextToText,AutoProcessor
    verify(path,models['4B'],False)
    if device=='cuda':
        from egl import check
        check()
        assert torch.cuda.device_count()==1 and torch.cuda.get_device_capability()==(7,0)
    dtype=torch.float16 if device=='cuda' else torch.bfloat16
    proc=AutoProcessor.from_pretrained(path,local_files_only=True)
    net=AutoModelForImageTextToText.from_pretrained(path,local_files_only=True,dtype=dtype,attn_implementation='eager',use_safetensors=True,device_map={'':device}).eval()
    print(json.dumps(dict(ready=True,torch=torch.__version__,transformers=transformers.__version__,device=device,revision=models['4B']['revision'])),file=channel,flush=True)
    for i,line in enumerate(sys.stdin):
        d=json.loads(line);t=time.monotonic()
        x,prompt,n=inputs(proc,d);x=x.to(device)
        if n:x['pixel_values']=x['pixel_values'].to(dtype)
        length=x.input_ids.shape[-1]
        if length+512>16384:print(json.dumps(dict(error='context limit')),file=channel,flush=True);continue
        with torch.inference_mode():ids=net.generate(**x,do_sample=False,max_new_tokens=512,use_cache=True)[0,length:]
        text=proc.decode(ids,skip_special_tokens=True)
        out=dict(model='Qwen3.5-4B',raw=text,images=n,seconds=time.monotonic()-t,template=prompt,
                 peak_bytes=torch.cuda.max_memory_allocated() if device=='cuda' else None,
                 usage=dict(prompt_tokens=length,completion_tokens=len(ids),total_tokens=length+len(ids)))
        try:
            if len(ids)==512:raise ValueError('length')
            msg=parse(text,d['tools'])
            for call in msg.get('tool_calls',[]):call['id']='native_'+str(i)
            out['choices']=[dict(message=msg,finish_reason='tool_calls' if msg.get('tool_calls') else 'stop')]
        except (ValueError,KeyError) as err:out['error']='native format '+str(err)
        print(json.dumps(out),file=channel,flush=True)
if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2])
