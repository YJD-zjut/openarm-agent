"""Post-exit DEBT-009: signed components from measured contact normals, no permission."""
from pathlib import Path
import json
import sys
import numpy as np
from r01_a11_guard import SIDE, PAD
from rua_r06.reconcile import lines, check


def analyze(row):
    output=[]
    for g,h,a,b,d,p,n,_ in row['pairs']:
        if a not in SIDE and b not in SIDE:
            continue
        normal=np.asarray(n)
        if a not in SIDE:
            g,h,a,b,normal=h,g,b,a,-normal
        side=SIDE[a]
        pads=np.asarray(row['pads'])
        start=pads[side]
        axis=pads[1-side]-start
        measure=float(normal@axis)
        check(np.isfinite(measure) and np.linalg.norm(axis)>0,'invalid geometry')
        output.append(dict(part=a,geom=g,body=b,plane_gap_m=d,
                    pad=g==PAD[side],projection=float((p-start)@axis/(axis@axis)),
                    dot_m=measure,cos=float(measure/(np.linalg.norm(normal)*np.linalg.norm(axis)))))
    check([(entry['part'],entry['body']) for entry in output]==
          [(part,b) for part,b,_ in row['fingers']],'pair ordering')
    for entry,(_,_,ok) in zip(output,row['fingers']):
        entry['recorded_local']=ok
    return output


def audit(root):
    ledger=lines(next(root.glob('?'*32+'.jsonl')))
    check(ledger[-1]['kind']=='end','unfinished')
    isolated,=[x for x in ledger if x['kind']=='isolated']
    key=isolated['receipt']['execution']
    op,=[x for x in lines(root/'control/audit.jsonl') if x['receipt']['execution']==key]
    check(op['receipt']['status']=='interrupted' and op['receipt']['first']['reason']=='unbound','scope')
    rows=[x for x in lines(root/'evaluation/a11.jsonl') if x['key']==[key,op['revision']]]
    check(len(rows)==len(op['samples']) and rows[-1]['terminal'],'coverage')
    out=[]
    for x,s in zip(rows,op['samples']):
        check(s[:2]==x['index'] and s[2]==x['time'] and s[3]==x['fingers'],'sample mismatch')
        if x['fingers']:
            out.append(dict(index=x['index'],time=x['time'],error=x['error'],contacts=analyze(x)))
    return dict(execution=key,first=op['receipt']['first'],samples=out,
                scope='Projection and signed normal only. AABB, force, grasp safety and permission not inferred.')


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
