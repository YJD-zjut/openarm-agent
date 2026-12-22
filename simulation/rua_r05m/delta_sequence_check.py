"""Differential original full-kernel vs state-carrying kernel delegation."""
import json,os,hashlib,inspect
from pathlib import Path
import torch,transformers
from transformers.models.qwen3_5.modeling_qwen3_5 import torch_chunk_gated_delta_rule as original
from rua_r05m.delta_sequence import delegated


def main():
    torch.set_num_threads(2);rows=[]
    for dtype in [torch.float32,torch.float16]:
        for seed,batch,length,heads,part in [(731,1,128,1,64),(17,2,129,2,64),(31,1,131,2,17)]:
            torch.manual_seed(seed)
            q=torch.randn(batch,length,heads,8,dtype=dtype);k=torch.randn_like(q);v=torch.randn_like(q)
            g=-torch.rand(batch,length,heads);beta=torch.rand(batch,length,heads,dtype=dtype)
            state=torch.randn(batch,heads,8,8)
            with torch.inference_mode():
                full,last=original(q,k,v,g,beta,initial_state=state,output_final_state=True,use_qk_l2norm_in_kernel=True)
                actual,final=delegated(original,part)(q,k,v,g,beta,initial_state=state,output_final_state=True,use_qk_l2norm_in_kernel=True)
            tolerance=1e-5 if dtype==torch.float32 else .002
            row=dict(seed=seed,batch=batch,length=length,heads=heads,part=part,dtype=str(dtype),output_max_abs=float((full-actual).abs().max()),state_max_abs=float((last-final).abs().max()),tolerance=tolerance,output_allclose=bool(torch.allclose(full,actual,rtol=tolerance,atol=tolerance)),state_allclose=bool(torch.allclose(last,final,rtol=tolerance,atol=tolerance)))
            rows.append(row);assert row['output_allclose']and row['state_allclose'],row
    out=Path(os.environ['R04_OUTPUT']);(out/'audit.json').write_text(json.dumps(dict(cases=rows,torch=torch.__version__,transformers=transformers.__version__,installed_source_sha256=hashlib.sha256(Path(inspect.getsourcefile(original)).read_bytes()).hexdigest(),pretrained_generations=0,physics_steps=0,scope='Synthetic CPU kernel only; declared FP32/FP16 tolerances, nonzero initial state, padding and batching. Not bitwise/full-model/multimodal/OOM or task-benefit evidence; no installed changes/default adoption.'),indent=2));print(json.dumps(rows,indent=2),flush=True)


if __name__=='__main__':main()
