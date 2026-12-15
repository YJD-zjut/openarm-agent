import torch, transformers, time
from torchvision.ops import nms
from transformers import Sam3Config,Sam3Model
torch.manual_seed(101)
print("RANDOM CONFIG ONLY",torch.__version__,transformers.__version__,torch.cuda.get_device_name(),torch.cuda.get_device_capability())
print(nms(torch.tensor([[0.,0,10,10],[1,1,9,9]],device='cuda'),torch.tensor([.9,.8],device='cuda'),.5))
c=Sam3Config()
c._attn_implementation='eager'
net=Sam3Model(c).eval().cuda()
print(sum(p.numel() for p in net.parameters()),net.config._attn_implementation)
with torch.inference_mode():
    start=time.monotonic()
    y=net(pixel_values=torch.randn(1,3,1008,1008,device='cuda'),input_ids=torch.tensor([[49406,1234,49407]],device='cuda'),attention_mask=torch.ones(1,3,dtype=torch.long,device='cuda'))
    for a in (y.pred_masks,y.pred_logits,y.pred_boxes):
        print(a.shape,torch.isfinite(a).all().item())
        assert torch.isfinite(a).all()
    print('seconds',time.monotonic()-start,'bytes',torch.cuda.max_memory_allocated())
