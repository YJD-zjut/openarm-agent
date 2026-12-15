"""Same-item sanity check, not a held-out metric."""
import torch
# Reuse processor and batch without running the training entry point.
from adapter19a import batch,examples,D
x,y,s=batch(examples[0])
ref=torch.load(D/'reference.pt',weights_only=True)
for k,v in ref.items():
 loss=torch.nn.functional.cross_entropy(v[0,:-1],y[0,s:])
 print(k,float(loss),examples[0]['messages'][-1]['content'])
