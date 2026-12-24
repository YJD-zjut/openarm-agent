"""Preserve the checkpoint backing storage, promote linear/embedding weights only during use."""
import torch
import bounded
from bounded import cpu

def mapped(*args,**kwargs):
    kwargs['dtype']=torch.bfloat16
    model=bounded.bounded(*args,**kwargs)
    saved=0
    for name,m in model.named_modules():
        if ("language_model" in name or name=="lm_head") and type(m) in (torch.nn.Linear,torch.nn.Embedding):
            # Use functional operations without touching the stored weights or tied parameters.
            assert m.weight.dtype==torch.bfloat16
            saved+=m.weight.numel()
            if type(m)==torch.nn.Linear:
                def linear(x,layer=m):
                    assert x.dtype==torch.float32
                    return torch.nn.functional.linear(x,layer.weight.float(),None if layer.bias is None else layer.bias.float())
                m.forward=linear
            else:
                assert m.max_norm is None
                def embed(x,layer=m):
                    return torch.nn.functional.embedding(x,layer.weight,layer.padding_idx).float()
                m.forward=embed
        else:
            for v in m.parameters(recurse=False):
                if v.is_floating_point():v.data=v.data.float()
            for v in m.buffers(recurse=False):
                if v.is_floating_point():v.data=v.data.float()
    print('mapped weight elements (including tied)',saved,flush=True)
    return model

if __name__=='__main__':
    cpu.AutoModelForImageTextToText.from_pretrained=mapped
    cpu.main()
