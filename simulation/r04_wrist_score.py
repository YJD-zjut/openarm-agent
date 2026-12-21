"""Post-run only. Read terminal TCP and joint angles, verify original prefix."""
import math,json
from scipy.spatial.transform import Rotation
from r04_result import rows,root,audit

def score():
    base=rows(root/'R04S01/evaluation/trace.jsonl')
    out=[]
    for i in range(21,25):
        tag=f'R04S{i}'
        d=root/tag
        audit(tag,False)
        t=rows(d/'evaluation/trace.jsonl')
        assert t[:10]==base[:10]
        if i==21:assert t==base[:64]
        for seg in rows(d/'control/audit.jsonl')[1:]:
            cmd,x,end=seg['cmd'],seg['end46'],seg['end']
            q=Rotation.from_quat
            out.append(dict(tag=tag,end=end,goal=cmd,error=seg['error'],
                            xyz_mm=1000*math.dist(cmd['xyz'],x['eef']),
                            rotation_rad=(q(cmd['quat'])*q(x['quat']).inv()).magnitude(),
                            joint7_rad=t[end-1]['state'][7]))
    assert out[0]['goal']==out[2]['goal']==out[4]['goal']
    return out
if __name__=='__main__':print(json.dumps(score(),indent=2))
