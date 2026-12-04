"""Read-only saved-trajectory/feedback FK attribution; no control operations."""
import json,numpy as np
from pathlib import Path
from scipy.spatial.transform import Rotation
from controllers.serial_chain_kinematics import SerialChainKinematics
p=Path('logs/fused_approach_20261129_authorized');plan=json.load(open(p/'approved_plan.json'));log=json.load(open(p/'execution.json'));m=SerialChainKinematics.from_urdf_file('generated/v10_bimanual_stock_gravity.urdf','right');q0=np.array(plan['points'][0]['positions']);qg=np.array(plan['points'][-1]['positions']);qa=np.array(log['joint_samples'][-1]['q']);T0=m.forward(q0);Tg=m.forward(qg);Ta=m.forward(qa);delta=qa-qg
# Integrate Jacobian along the goal->actual segment. Summed contributions reproduce
# finite FK delta without assigning unique physical causes to any motor.
contrib=np.zeros((3,7))
for x in (np.arange(80)+.5)/80:contrib+=m.numerical_jacobian(qg+x*delta)[:3,:]*delta[None,:]/80
command_xyz=np.array([m.forward(x['positions'])[:3,3] for x in plan['points']]);actual_xyz=np.array([m.forward(x['q'])[:3,3] for x in log['joint_samples']]);r={'motion_commands':0,'planned_tcp_delta_mm':((Tg[:3,3]-T0[:3,3])*1000).tolist(),'recorded_tail_tcp_delta_mm':((Ta[:3,3]-T0[:3,3])*1000).tolist(),'actual_minus_goal_tcp_mm':((Ta[:3,3]-Tg[:3,3])*1000).tolist(),'joint_actual_minus_goal_deg':np.rad2deg(delta).tolist(),'joint_fk_error_contributions_mm':{n:(contrib[:,i]*1000).tolist() for i,n in enumerate(m.joint_names)},'contribution_sum_mm':(contrib.sum(1)*1000).tolist(),'command_z_range_from_start_mm':((command_xyz[:,2].min()-T0[2,3])*1000,(command_xyz[:,2].max()-T0[2,3])*1000),'actual_z_range_from_start_mm':((actual_xyz[:,2].min()-T0[2,3])*1000,(actual_xyz[:,2].max()-T0[2,3])*1000),'scope':'Encoder FK and model decomposition only; no independent physical TCP accuracy or causal gain diagnosis','time_alignment_note':'Saved execution samples contain no timestamped controller-reference series; transient phase error is not inferred from host receipt time','visual_fact':'Post-motion image shows fingers close to cube; this does not require pretending exact TCP arrival'}
(p/'tracking_attribution.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
