"""Independent post-run kinematics: is the TCP path interpolation sufficient to identify the joint branch?"""
import sys,json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r01_shadow import Static

def compare(parent,trial):
    read=lambda p:[json.loads(l) for l in p.read_bytes().splitlines()]
    p=read(parent/'evaluation/trace.jsonl')
    t=read(trial/'evaluation/trace.jsonl')
    assert p[:263]==t[:263] and (trial/'actual.xml').read_bytes()==(parent/'actual.xml').read_bytes()
    k=Static(parent/'actual.xml')
    k.reset(p[262]['state'][1:k.m.nq+1])
    q0=np.array(p[262]['state'][1:8])
    original=read(parent/'control/audit.jsonl')[10]['cmd']
    qend,mm,rad=k.ik(np.array(p[9]['state'][1:8]),(np.array(original['xyz']),Rotation.from_quat(original['quat'])))
    assert mm<1 and rad<.01
    ops=read(trial/'control/audit.jsonl')[10:]
    rows=[]
    for j,op in enumerate(ops,1):
        qref=q0+(qend-q0)*j/5
        x,r=k.fk(qref)
        cmd=op['cmd']
        assert np.linalg.norm(x-cmd['xyz'])<1e-7 and (r*Rotation.from_quat(cmd['quat']).inv()).magnitude()<1e-7
        qactual=np.array(t[op['end']-1]['state'][1:8])
        x1,r1=k.fk(qactual)
        # Independent multistart at the exact issued TCP, seeded only with the segment start.
        qalt,d,a=k.ik(np.array(t[op['start']-1]['state'][1:8]),(x,r))
        rows.append(dict(end=op['end'],actual_tcp_mm=1000*np.linalg.norm(x1-x),actual_angle_rad=(r1*r.inv()).magnitude(),
            q4_reference=qref[3],q4_actual=qactual[3],q4_seeded=qalt[3],
            seeded_tcp_mm=d,seeded_rad=a,reference_hits=k.hits(qref),seeded_hits=k.hits(qalt),
            achieved_joint_distance_ref_rad=np.linalg.norm(qactual-qref),achieved_joint_distance_seeded_rad=np.linalg.norm(qactual-qalt)))
    return rows
if __name__=='__main__':print(json.dumps(compare(*map(Path,sys.argv[1:])),indent=2))
