"""No generation. Rebuild both sets of A17 processor inputs."""
import base64,hashlib,json,sys
from pathlib import Path
from probe import originals,native,project
from transformers import AutoProcessor
def digest(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False).encode()).hexdigest()
def main():
    import torch
    torch.set_num_threads(2)
    a=originals(Path(sys.argv[1]))
    proc=AutoProcessor.from_pretrained('../../../s9-local/4B',local_files_only=True)
    results=[]
    for i in range(43):
        d=json.loads(a[f'{i}.request.json'])
        r=json.loads(a[f'{i}.response.json'])
        before=digest(d)
        m=d['messages']
        p=dict(d,messages=project(m))
        assert digest(d)==before
        if i<=17:assert p==d,i
        if i>=16:
            assert p['messages'][-3:]==m[-3:]
            sid=json.loads(m[-2]['content'])['snapshot_id']
            for j in (0,2):
                c=m[-1]['content']
                assert base64.b64decode(c[j+1]['image_url']['url'].split(',')[1])==a[sid+c[j]['text']+'.png']
        x,t,n=native.inputs(proc,d)
        orig=x.input_ids.shape[1]
        if i<42:assert t==r['template'] and orig==r['prompt_tokens'] and n==r['images'],i
        else:assert orig==82739 and r.get('error')
        del x
        y,u,k=native.inputs(proc,p)
        results.append(dict(i=i,original_tokens=orig,projected_tokens=y.input_ids.shape[1],images=[n,k],
                            raw=before,projected=digest(p),latest=sid if i>=16 else None))
        del y
    print(json.dumps(results,indent=2))
if __name__=='__main__':main()
