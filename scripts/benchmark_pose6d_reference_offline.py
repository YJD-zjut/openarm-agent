"""Compare legacy/outbound generation and retime a saved reference. No robot I/O."""
import argparse,json,time,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
from controllers.serial_chain_kinematics import SerialChainKinematics
from prepare_fixed_pose_reference import plan
from planning.compensation_aware_reference import retime_outbound


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binding',type=Path,required=True)
    p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--motion-seconds',type=float,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();root=Path(__file__).resolve().parents[1]
    data=json.loads(a.binding.read_text());q=np.array(data['actual_rad']);goal=np.array(data['goal_tcp_matrix'])
    model=SerialChainKinematics.from_urdf_file(root/'generated/v10_bimanual_stock_gravity.urdf','right')
    origin=model.forward(q);common=dict(anchor=origin[:3,3],motion_seconds=a.motion_seconds,goal_rotation=goal[:3,:3])
    old_stats={};new_stats={}
    old=plan(model,q,goal[:3,3]-origin[:3,3],diagnostics=old_stats,**common)
    new=plan(model,q,goal[:3,3]-origin[:3,3],outbound_only=True,diagnostics=new_stats,**common)
    result={'offline_only':True,'legacy':old_stats,'outbound':new_stats,
            'prefix_max_abs_difference':float(abs(old[old[:,0]<=8+a.motion_seconds+1e-9]-new).max())}
    saved=np.loadtxt(a.reference,delimiter=',',skiprows=1)
    active=saved[saved[:,0]>=2-1e-9].copy();active[:,0]-=2
    began=time.perf_counter()
    _,result['retiming']=retime_outbound(model,active,a.motion_seconds,json.loads((root/'config/pose6d_timing_envelope.json').read_text()))
    result['retiming_compute_s']=time.perf_counter()-began
    with a.output.open('x') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
