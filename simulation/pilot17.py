from branches14 import execute
from decisions14 import ask, local
from reuse14 import pair
import time, json, base64, subprocess
from pathlib import Path
import numpy as np

D=Path("runs/pilot17")
T=["alphabet soup","tomato sauce"]
modes=["naive","pre","post","agree"]

def log(name,r):
    with (D/(name+".jsonl")).open("a") as f:
        print(json.dumps(r),file=f)

def query(i,t,v,f,image=None):
    req=ask(f,t,"first" if v=="far" else "close","none")
    if image:
        b64=base64.b64encode(image.read_bytes()).decode()
        req["messages"][0]["content"]=[dict(type="image_url",image_url=dict(url="data:image/png;base64,"+b64)),dict(type="text",text="Which can is raised by the gripper? Reply A for alphabet soup, B for tomato sauce, U if neither or unsure. Exactly one letter.")]
    k=str(i)+v
    (D/(k+".request.json")).write_text(json.dumps(req))
    st=time.monotonic()
    raw=local(req)
    (D/(k+".response.json")).write_text(json.dumps(raw))
    a=(raw["choices"][0]["message"]["content"] or "").strip()
    log("queries",dict(i=i,v=v,a=a,wall=time.monotonic()-st,usage=raw.get("usage")))
    return a if a in tuple("AB" if image else "LR") else "U"

def read(bank,x,t,fallback):
    if any(v is None for v in x) or set(r["label"] for r in bank)!=set(T):
        return fallback,None
    p=np.mean([r["feature"] for r in bank if r["label"]==t],axis=0)
    delta=float(p@(x[0]-x[1]))
    return ("L" if delta>0 else "R") if abs(delta)>1e-6 else fallback,delta

def main():
    D.mkdir()
    (D/"version").write_bytes(subprocess.check_output(["git","rev-parse","HEAD"]))
    bank={k:[] for k in modes}
    for i in range(1700,1716):
        f=Path("runs/cross14")/str(i)
        t=T[(i//2)%2]
        x=pair(f)
        far=query(i,t,"far",f)
        near=query(i,t,"near",f)
        a=dict(far=far,close=near)
        scores={}
        if i>=1708:
            for k in modes:
                a[k],scores[k]=read(bank[k],x,t,far)
            sides=list(dict.fromkeys([a["post"],*a.values()]))
        else:
            sides=[far]
        log("decisions",dict(i=i,t=t,a=a,scores=scores))
        for s in sides:
            if s=="U":continue
            r=execute(i,s)
            log("physical",r)
            print(i,s,r["result"],flush=True)
            if i>=1708 or r["result"]!="lift_motion":continue
            z=query(i,t,"post",f,Path("runs")/r["run"]/"terminal17.png")
            pre=None if near=="U" else (t if near==s else T[1-T.index(t)])
            post=None if z=="U" else T["AB".index(z)]
            feat=x["LR".index(s)]
            for k,label in dict(naive=t,pre=pre,post=post,agree=pre if pre==post else None).items():
                if label and feat is not None:
                    bank[k].append(dict(i=i,label=label,feature=feat.tolist()))
        if i<1708:log("bank",dict(i=i,bank=bank))
if __name__=="__main__":main()
