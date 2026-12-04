#!/usr/bin/env python3
"""Unsmoothed statistics for existing 64s X/Y closed-loop cycles. Offline only."""
import argparse,csv,json,sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.controllers.serial_chain_kinematics import SerialChainKinematics
p=argparse.ArgumentParser();p.add_argument('log',type=Path);p.add_argument('--axis',choices=['X','Y'],required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--motion-seconds',type=float,default=8.);a=p.parse_args()
if a.motion_seconds<=0:raise SystemExit('motion-seconds must be positive')
leg=a.motion_seconds;out_hold_end=24+leg;back_hold_end=36+2*leg;total=48+2*leg
if a.output.exists():raise SystemExit('Choose new output path')
rows=list(csv.DictReader(a.log.open()));t=np.array([float(r['elapsed_s']) for r in rows])
def cols(prefix,n):return np.array([[float(r[f'{prefix}{j}']) for j in range(1,n+1)] for r in rows])
actual=np.array([[float(r[f'p{k}_actual']) for k in 'xyz'] for r in rows]);target=np.array([[float(r[f'p{k}_ref']) for k in 'xyz'] for r in rows]);q=cols('q_actual',7);nominal=cols('q_ref',7);cmd=cols('q_cmd',7);corr=cols('correction',7);error=target-actual;norm=np.linalg.norm(error,axis=1)
complete=t[-1]>=total-.1
s={'completed':bool(complete),'axis':a.axis,'source_log':str(a.log),'samples':len(rows),'duration_s':float(t[-1]),'motion_leg_seconds':leg,'encoder_FK_only':True,'no_independent_physical_TCP_accuracy':True}
if complete:
 base=actual[(t>=10)&(t<12)].mean(axis=0);out=actual[(t>=out_hold_end-2)&(t<out_hold_end)].mean(axis=0);back=actual[(t>=back_hold_end-2)&(t<back_hold_end)].mean(axis=0);tail=t>=t[-1]-2;final=actual[tail].mean(axis=0);moving=t>=12
 kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right');r0=kin.forward(q[0])[:3,:3];angles=np.array([Rotation.from_matrix(kin.forward(v)[:3,:3]@r0.T).magnitude() for v in q]);z=actual[moving,2]-base[2];zi=np.flatnonzero(moving)[np.argmax(np.abs(z))]
 s.update(initial_mean_xyz_m=base.tolist(),out_actual_delta_xyz_mm=((out-base)*1000).tolist(),out_hold_mean_error_norm_mm=float(norm[(t>=out_hold_end-2)&(t<out_hold_end)].mean()*1000),return_hold_residual_xyz_mm=((back-base)*1000).tolist(),final_return_residual_xyz_mm=((final-base)*1000).tolist(),final_return_residual_norm_mm=float(np.linalg.norm(final-base)*1000),process_max_abs_Z_deviation_mm=float(np.abs(z).max()*1000),process_Z_peak_signed_mm=float((actual[zi,2]-base[2])*1000),process_Z_peak_time_s=float(t[zi]),XYZ_tracking_RMSE_mm=(np.sqrt(np.mean(error[moving]**2,axis=0))*1000).tolist(),process_max_3D_reference_error_mm=float(norm[moving].max()*1000),final_2s_mean_error_norm_mm=float(norm[tail].mean()*1000),final_2s_actual_axis_span_mm=(np.ptp(actual[tail],axis=0)*1000).tolist(),max_correction_rad_per_joint=np.abs(corr).max(axis=0).tolist(),max_command_actual_error_rad=float(np.abs(cmd-q).max()),joint_limit_saturation_samples=sum(int(r['saturated']) for r in rows),correction_cap_samples=int(np.any(np.abs(corr)>=.08-1e-9,axis=1).sum()),max_orientation_change_from_initial_deg=float(np.degrees(angles.max())),final_orientation_change_from_initial_deg=float(np.degrees(angles[-1])),final_absolute_orientation_error_deg=float(np.degrees(float(rows[-1]['orientation_rad']))),final_nominal_q_ref=nominal[-1].tolist(),final_correction_rad=corr[-1].tolist(),final_velocity_filter_rad_s=cols('dq_filtered',7)[-1].tolist(),final_published_q=cols('q_published',7)[-1].tolist(),final_mathematical_q_cmd=cmd[-1].tolist(),final_actual_q=q[-1].tolist(),initial_actual_q=q[0].tolist(),initial_correction_rad=corr[0].tolist(),initial_to_final_actual_change_rad=(q[-1]-q[0]).tolist(),max_observed_correction_rate_rad_s=float((np.abs(np.diff(corr,axis=0))/np.diff(t)[:,None]).max()))
a.output.write_text(json.dumps(s,indent=2)+'\n');print(json.dumps({k:s[k] for k in ['completed','duration_s','out_actual_delta_xyz_mm','final_return_residual_norm_mm','process_max_abs_Z_deviation_mm','max_orientation_change_from_initial_deg','correction_cap_samples'] if k in s},indent=2))
