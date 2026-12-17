"""Read-only S03 physical-record contrast; no simulation execution."""
import argparse,json,math,xml.etree.ElementTree as ET
from pathlib import Path

def rows(p):return [json.loads(l) for l in p.read_text().splitlines()]
def run(root,xml):
    joints=ET.parse(xml).getroot().find('worldbody').findall('.//joint')
    nq=sum({'free':7,'ball':4}.get(j.get('type','hinge'),1) for j in joints)
    nv=sum({'free':6,'ball':3}.get(j.get('type','hinge'),1) for j in joints)
    result={};prefix=[]
    for name in ('zero','target'):
        p=root/name;trace=rows(p/'evaluation/trace.jsonl');a=rows(p/'control/audit.jsonl')
        assert len(trace)==71 and len(a)==4
        prefix.append(trace[:47]);goal=a[1]['cmd']['xyz'];out=[]
        for item in a:
            steps=item['end']-item['start']
            assert item['receipt']['steps']==steps and item['scans']==steps*25
            assert item['receipt']['status']=='segment_finished' and not item['error']
        for item in a[2:]:
            state=trace[item['end']-1]['state'];assert len(state)==1+nq+nv
            assert abs(state[0]-item['end']*.05)<1e-9
            delta=[x-y for x,y in zip(item['end46']['eef'],goal)]
            out.append(dict(start=item['start'],end=item['end'],command=item['cmd'],residual_m=math.sqrt(sum(x*x for x in delta)),max_arm_qvel_rad_s=max(map(abs,state[1+nq:1+nq+7]))))
        result[name]=out
    assert prefix[0]==prefix[1]
    return dict(first_47_steps_identical=True,qpos_count=nq,qvel_count=nv,results=result,scope='one empty-load paired contrast; no physical stop or loaded hold validation')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('xml',type=Path);args=p.parse_args();print(json.dumps(run(args.root,args.xml),indent=2))
