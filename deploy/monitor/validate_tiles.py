"""Run in pinned server Transformers 5.3.0 env, no downloads."""
from query_tiles import torch, qwen, original, tiled
from types import SimpleNamespace

torch.manual_seed(31)
mod = qwen.Qwen3_5Attention.__new__(qwen.Qwen3_5Attention)
torch.nn.Module.__init__(mod)
mod.config = SimpleNamespace(output_attentions=False)
mod.num_key_value_groups = 2
mod.eval()
with torch.inference_mode():
    for n in (512,513,1537):
        query = torch.randn(1,4,n,64,device='cuda',dtype=torch.float16)
        key,value = torch.randn(2,1,2,n,64,device='cuda',dtype=torch.float16)
        mask = torch.full((1,1,n,n),-torch.inf,device='cuda',dtype=torch.float16).triu(1)
        mask[...,2:,:2] = -torch.inf
        args = mod,query,key,value,mask
        a,_ = original(*args,scaling=.125)
        b,weights = tiled(*args,scaling=.125)
        assert (weights is None)==(n>512)
        print(n,float((a-b).abs().max()))
        torch.testing.assert_close(a,b,atol=1.e-3,rtol=1.e-3)
