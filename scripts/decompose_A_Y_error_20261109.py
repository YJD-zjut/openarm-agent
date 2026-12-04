"""Offline Y incremental FK error decomposition, straight joint-error paths."""
import json
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics

def main():
    root=Path(__file__).resolve().parents[1]
    src=root/'results/mit_daily_20261109/v4_round/direction_effort_analysis.json'
    data=json.loads(src.read_text());kin=SerialChainKinematics.from_urdf_file(root/'generated/v10_bimanual_stock_gravity.urdf','right')
    nodes,weights=np.polynomial.legendre.leggauss(5)
    def decompose(ref,actual):
        delta=actual-ref;columns=np.zeros((3,7));epsilon=1e-6
        for s,w in zip((nodes+1)/2,weights/2):
            q=ref+s*delta
            for j in range(7):
                d=np.zeros(7);d[j]=epsilon
                columns[:,j]+=w*(kin.forward(q+d)[:3,3]-kin.forward(q-d)[:3,3])/(2*epsilon)*delta[j]
        return columns
    out=[]
    for t in data['trials']:
        poses=[]
        for phase in ['x_back_hold','y_out_hold']:
            poses.append(tuple(np.array([t['joints'][str(j)]['phases'][phase][field] for j in range(1,8)]) for field in ['reference_mean_rad','actual_mean_rad']))
        (r0,a0),(r1,a1)=poses
        c=(decompose(r1,a1)-decompose(r0,a0))*1000
        actual=(kin.forward(a1)[:3,3]-kin.forward(a0)[:3,3])*1000
        reference=(kin.forward(r1)[:3,3]-kin.forward(r0)[:3,3])*1000
        remainder=actual-reference-c.sum(axis=1)
        assert np.max(abs(remainder))<.001
        out.append({'source':t['source'],'actual_increment_mm':actual.tolist(),'reference_increment_mm':reference.tolist(),
                    'incremental_error_mm':(actual-reference).tolist(),'joint_contribution_xyz_mm':c.T.tolist(),'decomposition_residual_mm':remainder.tolist()})
    dst=root/'results/mit_daily_20261109/v4_round/Y_error_decomposition.json'
    with dst.open('x') as f:json.dump({'offline_only':True,'trials':out,'limitations':'Model FK only; contribution attribution depends on chosen straight reference-to-actual error path. Not independent TCP accuracy or causal identification.'},f,indent=2)
    for x in out:print(Path(x['source']).parent.name,'Y errors byJ1..7',np.round(np.array(x['joint_contribution_xyz_mm'])[:,1],3).tolist())

if __name__=='__main__':main()
