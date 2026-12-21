"""Isolated Transformers 5.3 native Gated DeltaNet prefill. No processor or token edits."""
import hashlib,json,os,sys
from pathlib import Path

def tile(fn,span=2):
    """Split independent value heads. Every head retains the entire native recurrence."""
    def run(query,key,value,g,beta,chunk_size=64,initial_state=None,output_final_state=False,
            use_qk_l2norm_in_kernel=False):
        import torch
        inputs=query,key,value,g,beta
        n=query.shape[2]
        if n==0 or any(x.shape[2]!=n for x in inputs):raise ValueError('head axis')
        result=value.new_empty(value.shape)
        states=[]
        for i in range(0,n,span):
            h=slice(i,i+span)
            block,state=fn(*(x[:,:,h].contiguous() for x in inputs),chunk_size=chunk_size,
                    initial_state=None if initial_state is None else initial_state[:,h],
                    output_final_state=output_final_state,use_qk_l2norm_in_kernel=use_qk_l2norm_in_kernel)
            result[:,:,h]=block
            if output_final_state:states.append(state)
        return result,torch.cat(states,dim=1) if states else None
    return run

def install(path):
    import torch
    from transformers.models.qwen3_5 import modeling_qwen3_5 as q
    if hashlib.sha256(Path(q.__file__).read_bytes()).hexdigest()!='0e7410f5251e5c324a5628c5340ee3551f7a6a505ce398569fcc3b5f3ac07f7a':
        raise RuntimeError('library drift')
    assert q.chunk_gated_delta_rule is None
    fn=q.torch_chunk_gated_delta_rule
    candidate=tile(fn)
    torch.manual_seed(31)
    stats=[]
    with torch.inference_mode():
        for n in (63,4096,4097,8255):
            x=[torch.randn(1,n,4,128,device='cuda',dtype=torch.float16) for _ in range(3)]
            x.extend([-torch.rand(1,n,4,device='cuda'),torch.rand(1,n,4,device='cuda',dtype=torch.float16)])
            params=dict(use_qk_l2norm_in_kernel=True,output_final_state=True)
            a,b=fn(*x,**params)
            c,d=candidate(*x,**params)
            stats.append([n,torch.equal(a,c),torch.equal(b,d),float((a-c).abs().max()),float((b-d).abs().max())])
    path.write_text(json.dumps(stats))
    if not all(x[1] and x[2] for x in stats):raise RuntimeError('numerical mismatch')
    q.torch_chunk_gated_delta_rule=candidate

if __name__=='__main__':
    from open_worker import main
    install(Path(__file__).with_name('numeric.json'))
    main(Path(sys.argv[1]),'cuda')
