"""Inspect the sign test in isolation. No relaxation or label changes."""
from pathlib import Path
import gzip,sys,json,math
from r01_a11_guard import SIDE,PAD,BOTTLES

def audit(tag):
    examined=small=positive=0
    examples={}
    with gzip.open(Path('r03c_data',tag,'a11.jsonl.gz')) as f:
        for r in map(json.loads,f):
            for g,h,i,j,d,p,n,_ in r['pairs']:
                if j in SIDE:i,j,g,n=j,i,h,[-q for q in n]
                if i not in SIDE or j not in BOTTLES:continue
                k=SIDE[i]
                if g not in (PAD[k],PAD[k]-1):continue
                a,b=r['pads'][::1-2*k]
                v=[y-x for x,y in zip(a,b)]
                span=math.dist(a,b)
                u=sum((x-y)*z for x,y,z in zip(p,a,v))/span**2
                if not 0<u<1:continue
                examined+=1
                dot=sum(x*y for x,y in zip(v,n))/span
                if abs(dot)<1e-12:
                    small+=1
                    positive+=int(dot>0)
                    examples.setdefault(str(dot>0),dict(index=r['index'],time=r['time'],action=r['action'],geom=g,
                        body=j,cosine=dot,normal=n,fraction=u,error=r['error'],hits=r['fingers']))
    return dict(between_centers=examined,near_perpendicular=small,positive_sign_only=positive,examples=examples)
if __name__=='__main__':print(json.dumps({t:audit(t) for t in sys.argv[1:]},indent=2))
