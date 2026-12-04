#!/usr/bin/env python3
"""Reproducible OFFLINE analysis; no ROS, CAN, commands or control-source edits.
Original samples are never filtered/smoothed/replaced. Figures use logged data;
rotation and geometric attribution use the existing audited URDF.
"""
import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.controllers.serial_chain_kinematics import SerialChainKinematics

RUNS = {
    'static': ('logs/cartesian_closed_static_20261112_01.csv', 'Static position hold', None),
    'rate002': ('logs/cartesian_Y_closed_20261112_01.csv', 'Y cycle: correction rate 0.02 rad/s', .02),
    'rate001': ('logs/cartesian_Y_rate001_20261112_01.csv', 'Y cycle: correction rate 0.01 rad/s', .01),
}
AXES = ['X', 'Y', 'Z']
COLORS = ['tab:red', 'tab:green', 'tab:blue']


def serial(value):
    if isinstance(value, np.ndarray): return value.tolist()
    if isinstance(value, np.generic): return value.item()
    raise TypeError(type(value).__name__)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, default=serial, allow_nan=False)+'\n')


def sustained(t, values, threshold, start, end, dwell=1.):
    """First time a FULL dwell interval is available and continuously in band."""
    for i in np.flatnonzero((t >= start) & (t <= end)):
        k = np.searchsorted(t, t[i]+dwell)
        if k < len(t) and t[k] <= end and np.all(values[i:k+1] <= threshold):
            return float(t[i])
    return None


def settled_to_end(t, values, threshold, start, end, dwell=1.):
    """First time in band for the REST of the defined phase, >=1s observed."""
    ids=np.flatnonzero((t>=start)&(t<=end))
    if not len(ids): return None
    suffix_max=np.maximum.accumulate(values[ids][::-1])[::-1]
    candidates=ids[(suffix_max<=threshold)&(t[ids[-1]]-t[ids]>=dwell)]
    return float(t[candidates[0]]) if len(candidates) else None


def shapley_rotation(model, start, end):
    """SO(3) log geometric allocation in base axes, not force causation."""
    baseline=model.forward(start)[:3,:3]
    values=[]
    for mask in range(128):
        q=np.array([end[j] if mask&(1<<j) else start[j] for j in range(7)])
        values.append(Rotation.from_matrix(model.forward(q)[:3,:3]@baseline.T).as_rotvec())
    allocation=np.zeros((7,3))
    for j in range(7):
        for mask in range(128):
            if mask&(1<<j):continue
            k=mask.bit_count();w=math.factorial(k)*math.factorial(6-k)/math.factorial(7)
            allocation[j]+=w*(values[mask|(1<<j)]-values[mask])
    assert np.max(np.abs(allocation.sum(axis=0)-values[-1]))<1e-12
    return np.degrees(allocation)


def excursions(t, norm, threshold, start=12.):
    mask = (t >= start) & (norm > threshold)
    boundaries = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return [{'start_s':float(t[a]), 'last_above_s':float(t[b-1]),
             'first_back_in_band_s':float(t[b]) if b < len(t) else None,
             'duration_to_reentry_s':float(t[b]-t[a]) if b < len(t) else None,
             'peak_mm':float(norm[a:b].max()*1000)}
            for a,b in zip(boundaries[::2],boundaries[1::2])]


def crossing(t, x, threshold, start=12., end=32.):
    ids = np.flatnonzero((t >= start) & (t < end) & (x >= threshold))
    if not len(ids): return None
    i = ids[0]
    if i == 0 or x[i] == x[i-1]: return float(t[i])
    return float(t[i-1]+(threshold-x[i-1])*(t[i]-t[i-1])/(x[i]-x[i-1]))


def shapley_translation(model, start, end):
    """Exact geometric allocation over 7 joint changes, NOT causal dynamics."""
    n = 7
    values = []
    for mask in range(1 << n):
        pose = np.array([end[j] if mask & (1 << j) else start[j] for j in range(n)])
        values.append(model.forward(pose)[:3,3])
    result = np.zeros((n,3))
    for j in range(n):
        for mask in range(1 << n):
            if mask & (1 << j): continue
            k = mask.bit_count()
            weight = math.factorial(k)*math.factorial(n-k-1)/math.factorial(n)
            result[j] += weight*(values[mask | (1 << j)]-values[mask])
    assert np.max(np.abs(result.sum(axis=0)-(values[-1]-values[0]))) < 1e-12
    return result*1000


def phases(axes, static=False):
    if static: return
    for ax in np.atleast_1d(axes):
        ax.axvspan(12,20,color='orange',alpha=.07)
        ax.axvspan(32,40,color='purple',alpha=.06)
        for x in [12,20,32,40,52]: ax.axvline(x,color='.7',lw=.6)


def save(fig, path, pdf):
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    pdf.savefig(fig)
    plt.close(fig)


def load_run(path, model):
    with path.open() as stream: rows = list(csv.DictReader(stream))
    def cols(prefix,n):
        return np.array([[float(r[f'{prefix}{j}']) for j in range(1,n+1)] for r in rows])
    t = np.array([float(r['elapsed_s']) for r in rows])
    assert np.isfinite(t).all() and (np.diff(t)>0).all()
    q,ff,cmd = cols('q_actual',7),cols('q_ref',7),cols('q_cmd',7)
    a = np.array([model.forward(v) for v in q])
    f = np.array([model.forward(v) for v in ff])
    c = np.array([model.forward(v) for v in cmd])
    actual = np.array([[float(r[f'p{k}_actual']) for k in 'xyz'] for r in rows])
    target = np.array([[float(r[f'p{k}_ref']) for k in 'xyz'] for r in rows])
    error = target-actual
    assert np.max(np.abs(a[:,:3,3]-actual))<1e-10
    assert np.max(np.abs(f[:,:3,3]-target))<1e-10
    ra,rf,rc = a[:,:3,:3],f[:,:3,:3],c[:,:3,:3]
    er = Rotation.from_matrix(rf @ ra.transpose(0,2,1)).as_rotvec()
    drift = Rotation.from_matrix(ra @ ra[0].T).as_rotvec()
    ref_drift = Rotation.from_matrix(rf @ rf[0].T).as_rotvec()
    cmd_extra = Rotation.from_matrix(rc @ rf.transpose(0,2,1)).as_rotvec()
    assert np.max(np.abs(np.linalg.norm(er,axis=1)-np.array([float(r['orientation_rad']) for r in rows])))<1e-10
    return dict(rows=rows,t=t,q=q,ff=ff,cmd=cmd,pos=actual,ref=target,e=error,
                norm=np.linalg.norm(error,axis=1),corr=cols('correction',7),
                dq=cols('dq_actual',7),filtered=cols('dq_filtered',7),damping=cols('damping',7),
                er=er,drift=drift,ref_drift=ref_drift,cmd_extra=cmd_extra,ra=ra)


def plot_run(key,title,d,out,pdf):
    t = d['t']
    fig,axs=plt.subplots(3,1,figsize=(11,8),sharex=True)
    for j,ax in enumerate(axs):
        ax.plot(t,d['ref'][:,j]*1000,'k--',lw=1,label='Current target (FK of feedforward)')
        ax.plot(t,d['pos'][:,j]*1000,color=COLORS[j],lw=1,label='Actual encoder FK')
        ax.set_ylabel(f'{AXES[j]} (mm)');ax.grid(alpha=.25);ax.legend(fontsize=8)
    axs[0].set_title(title+' | TCP in openarm_body_link0');axs[-1].set_xlabel('Elapsed time (s)');phases(axs,key=='static');save(fig,out/f'{key}_xyz.png',pdf)
    fig,axs=plt.subplots(2,1,figsize=(11,7),sharex=True)
    axs[0].plot(t,d['norm']*1000,lw=1,color='k',label='3D tracking error to current reference')
    for limit in [5,3,2,1]:axs[0].axhline(limit,ls='--',lw=.7,label=f'{limit} mm')
    for j in range(3):axs[1].plot(t,d['e'][:,j]*1000,color=COLORS[j],lw=.9,label=AXES[j])
    axs[0].set_ylabel('Error norm (mm)');axs[1].set_ylabel('Target - actual (mm)');axs[0].set_title(title+' | Error convergence')
    for ax in axs:ax.grid(alpha=.25);ax.legend(fontsize=8,ncol=3)
    axs[-1].set_xlabel('Elapsed time (s)');phases(axs,key=='static');save(fig,out/f'{key}_error.png',pdf)
    fig,axs=plt.subplots(2,1,figsize=(11,8),sharex=True)
    for j in range(7):
        axs[0].plot(t,d['corr'][:,j],lw=.9,label=f'J{j+1}')
        axs[1].plot(t,np.degrees(d['cmd'][:,j]-d['q'][:,j]),lw=.8,label=f'J{j+1}')
    axs[0].set_ylim(-.085,.085);axs[0].axhline(.08,color='.5',ls='--');axs[0].axhline(-.08,color='.5',ls='--')
    axs[0].set_ylabel('Cumulative correction (rad)');axs[1].set_ylabel('Command - actual (deg)');axs[0].set_title(title+' | Joint correction and inner tracking')
    for ax in axs:ax.grid(alpha=.25);ax.legend(ncol=7,fontsize=8)
    axs[-1].set_xlabel('Elapsed time (s)');phases(axs,key=='static');save(fig,out/f'{key}_correction.png',pdf)
    fig,axs=plt.subplots(4,1,figsize=(11,12),sharex=True)
    for values,ax,label in [(d['er'],axs[0],'Ref - actual rotation error'),(d['drift'],axs[1],'Actual rotation from actual start'),(d['ref_drift'],axs[2],'Nominal reference rotation from start'),(d['cmd_extra'],axs[3],'Command rotation due to correction + damping')]:
        for j in range(3):ax.plot(t,np.degrees(values[:,j]),color=COLORS[j],lw=.8,label=f'Base {AXES[j]} component')
        ax.plot(t,np.degrees(np.linalg.norm(values,axis=1)),color='k',ls='--',lw=.8,label='Angle norm')
        ax.set_ylabel('deg');ax.set_title(label,fontsize=10);ax.grid(alpha=.25);ax.legend(fontsize=7,ncol=4)
    fig.suptitle(title+' | SO(3) rotation vectors in base axes (not Euler angles)',y=1.0)
    axs[-1].set_xlabel('Elapsed time (s)');phases(axs,key=='static');save(fig,out/f'{key}_orientation.png',pdf)


def analyze(key,d,rate,model,out,pdf):
    t=d['t'];static=key=='static';base=np.array([0]) if static else np.flatnonzero((t>=10)&(t<12))
    q0=d['q'][base].mean(axis=0);ff0=d['ff'][base].mean(axis=0);p0=d['pos'][base].mean(axis=0)
    joint_rate=np.diff(d['corr'],axis=0)/np.diff(t)[:,None]
    age=(np.array([int(r['wall_ns'])-int(r['state_stamp_ns']) for r in d['rows']],dtype=float))/1e9
    drift_angle=np.linalg.norm(d['drift'],axis=1);angle_index=int(np.argmax(drift_angle));vec=d['drift'][angle_index];toolvec=d['ra'][0].T@vec
    metrics={'samples':len(t),'duration_s':float(t[-1]),'initial_actual_q':q0,'initial_nominal_q':ff0,'initial_correction':d['corr'][base].mean(axis=0),
             'initial_error_norm_mm':float(d['norm'][0]*1000),'final2s_error_norm_mm':float(d['norm'][t>=t[-1]-2].mean()*1000),
             'correction_cap_reached_samples':int(np.sum(np.any(np.abs(d['corr'])>=.08-1e-9,axis=1))),
             'max_correction_rad_per_joint':np.max(np.abs(d['corr']),axis=0),
             'max_observed_correction_rate_rad_s':float(np.abs(joint_rate).max()),
             'deadband_freeze_violation_intervals':int(np.sum((d['norm'][1:]<=.001)&(np.max(np.abs(np.diff(d['corr'],axis=0)),axis=1)>1e-10))),
             'state_age_ms_percentiles':np.percentile(age*1000,[0,50,95,100]),
             'control_interval_ms_percentiles':np.percentile(np.diff(t)*1000,[0,50,95,100]),
             'max_actual_orientation_change_deg':float(np.degrees(drift_angle[angle_index])),
             'orientation_peak_time_s':float(t[angle_index]),'orientation_peak_rotation_vector_base_deg':np.degrees(vec),
             'orientation_peak_unit_axis_base':vec/np.linalg.norm(vec) if np.linalg.norm(vec)>0 else vec,
             'orientation_peak_rotation_vector_initial_tool_deg':np.degrees(toolvec),
             'max_nominal_reference_orientation_change_deg':float(np.degrees(np.linalg.norm(d['ref_drift'],axis=1)).max()),
             'max_command_extra_orientation_deg':float(np.degrees(np.linalg.norm(d['cmd_extra'],axis=1)).max()),
             'final_actual_orientation_change_deg':float(np.degrees(drift_angle[-1])),
             'initial_abs_orientation_error_deg':float(np.degrees(np.linalg.norm(d['er'][0]))),
             'final_abs_orientation_error_deg':float(np.degrees(np.linalg.norm(d['er'][-1])))}
    if rate:
        metrics['rate_clip_fraction_per_joint']=np.mean(np.abs(joint_rate)>=rate*.999,axis=0)
    events=[]
    if static:
        metrics['final_settled_from_enable_s']={f'{mm}mm':settled_to_end(t,d['norm'],mm/1000,0,t[-1]) for mm in [5,3,2,1]}
        metrics['convergence_from_enable_s']={f'{mm}mm':sustained(t,d['norm'],mm/1000,0,t[-1]) for mm in [5,3,2,1]}
        event_indices={'orientation_peak':angle_index}
    else:
        metrics['endpoint_arrival']={}
        for name,start,hold,end in [('out',12,20,32),('return',32,40,52)]:
            goal=d['ref'][(t>=end-2)&(t<end)].mean(axis=0)
            distances=np.linalg.norm(d['pos']-goal,axis=1)
            metrics['endpoint_arrival'][name]={}
            for mm in [5,3,2]:
                arrival=sustained(t,distances,mm/1000,start,end)
                settled=settled_to_end(t,distances,mm/1000,start,end)
                metrics['endpoint_arrival'][name][f'{mm}mm']={'first_full_1s_absolute_time_s':arrival,'from_motion_start_s':None if arrival is None else arrival-start,'relative_to_hold_start_s':None if arrival is None else arrival-hold,'final_settled_absolute_time_s':settled,'final_settled_from_motion_start_s':None if settled is None else settled-start,'final_settled_relative_to_hold_start_s':None if settled is None else settled-hold}
        metrics['tracking_error_excursions']={f'{mm}mm':excursions(t,d['norm'],mm/1000) for mm in [5,3,2]}
        actual_half=crossing(t,d['pos'][:,1],p0[1]+.01)
        target_half=crossing(t,d['ref'][:,1],d['ref'][base,1].mean()+.01)
        metrics['Y_half_displacement_delay_s']=None if actual_half is None else actual_half-target_half
        ids=np.flatnonzero(t>=12);peak=ids[np.argmax(np.abs(d['pos'][ids,2]-p0[2]))]
        event_indices={'Z_peak':int(peak),'orientation_peak':angle_index}
        for name,start,end in [('out_motion',12,20),('return_motion',32,40)]:
            ids=np.flatnonzero((t>=start)&(t<end));event_indices[name+'_Z_peak']=int(ids[np.argmax(np.abs(d['pos'][ids,2]-p0[2]))])
        metrics['Z_peak_time_s']=float(t[peak]);metrics['Z_peak_signed_mm']=float((d['pos'][peak,2]-p0[2])*1000)
    for name,k in event_indices.items():
        actual_alloc=shapley_translation(model,q0,d['q'][k]);reference_alloc=shapley_translation(model,ff0,d['ff'][k]);allocation=actual_alloc-reference_alloc
        event={'name':name,'time_s':float(t[k]),'xyz_error_mm':d['e'][k]*1000,'actual_xyz_change_mm':(d['pos'][k]-p0)*1000,
               'joint_actual_minus_nominal_deg':np.degrees(d['q'][k]-d['ff'][k]),
               'joint_error_change_from_initial_deg':np.degrees((d['q'][k]-d['ff'][k])-(q0-ff0)),
               'command_minus_actual_deg':np.degrees(d['cmd'][k]-d['q'][k]),
               'cumulative_correction_rad':d['corr'][k],'correction_change_from_initial_rad':d['corr'][k]-d['corr'][base].mean(axis=0),
               'joint_geometric_incremental_tracking_error_xyz_mm':allocation,
               'geometric_allocation_note':'Exact Shapley FK allocation, actual change minus nominal change; not a causal identification of force/friction/controller gain.',
               'largest_abs_Z_contributors':np.argsort(-np.abs(allocation[:,2]))[:3]+1}
        events.append(event)
        with (out/f'{key}_{name}_joint_attribution.csv').open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['joint','actual_minus_nominal_deg','error_change_deg','corr_rad','corr_change_rad','geometric_error_X_mm','geometric_error_Y_mm','geometric_error_Z_mm'])
            for j in range(7):w.writerow([j+1,event['joint_actual_minus_nominal_deg'][j],event['joint_error_change_from_initial_deg'][j],d['corr'][k,j],event['correction_change_from_initial_rad'][j],*allocation[j]])
    # Separate actual start-relative rotation, nominal reference error and the
    # commanded rotation introduced by the position-only correction.
    angular_actual=shapley_rotation(model,d['q'][0],d['q'][angle_index])
    angular_command=shapley_rotation(model,d['ff'][angle_index],d['cmd'][angle_index])
    metrics['orientation_peak_actual_joint_rotation_allocation_base_deg']=angular_actual
    metrics['orientation_peak_command_correction_rotation_allocation_base_deg']=angular_command
    metrics['largest_actual_orientation_contributors']=np.argsort(-np.linalg.norm(angular_actual,axis=1))[:3]+1
    metrics['initial_to_final_joint_change_deg']=np.degrees(d['q'][-1]-d['q'][0])
    metrics['initial_to_final_correction_change_rad']=d['corr'][-1]-d['corr'][0]
    with (out/f'{key}_orientation_joint_attribution.csv').open('w',newline='') as stream:
        writer=csv.writer(stream);writer.writerow(['joint','actual_base_X_deg','actual_base_Y_deg','actual_base_Z_deg','cmd_extra_X_deg','cmd_extra_Y_deg','cmd_extra_Z_deg'])
        for j in range(7):writer.writerow([j+1,*angular_actual[j],*angular_command[j]])
    metrics['events']=events
    if not static:
        k=event_indices['Z_peak'];mask=(t>=t[k]-4)&(t<=t[k]+4)
        fig,axs=plt.subplots(4,1,figsize=(11,11),sharex=True)
        axs[0].plot(t[mask],(d['pos'][mask,2]-p0[2])*1000,color='tab:blue',label='Z from initial actual')
        for j in range(7):
            axs[1].plot(t[mask],np.degrees((d['q']-d['ff'])[mask,j]),lw=.8,label=f'J{j+1}')
            axs[2].plot(t[mask],d['corr'][mask,j],lw=.8,label=f'J{j+1}')
            axs[3].plot(t[mask],d['dq'][mask,j],lw=.8,label=f'J{j+1}')
        for ax in axs:ax.axvline(t[k],color='k',ls='--',lw=.8);ax.grid(alpha=.25);ax.legend(fontsize=7,ncol=7)
        for ax,label in zip(axs,['Z change (mm)','Actual - nominal (deg)','Correction (rad)','Reported velocity (rad/s)']):ax.set_ylabel(label)
        axs[0].set_title(f'{key}: Z peak context, unfiltered samples');axs[-1].set_xlabel('Elapsed time (s)');save(fig,out/f'{key}_Z_peak_context.png',pdf)
    # Local redundancy feasibility only, not a deployed pose controller.
    nullspace=[]
    for i in sorted(set([0,len(t)-1,*event_indices.values(),*range(0,len(t),100)])):
        jac=model.numerical_jacobian(d['q'][i]);jp,jw=jac[:3],jac[3:]
        projector=np.eye(7)-np.linalg.pinv(jp,rcond=1e-8)@jp
        angular=jw@projector;sv=np.linalg.svd(angular,compute_uv=False)
        nullspace.append({'time_s':float(t[i]),'position_rank':int(np.linalg.matrix_rank(jp,tol=1e-8)),
                          'angular_rank_in_position_nullspace':int(np.sum(sv>1e-8)),
                          'angular_nullspace_singular_values':sv,'position_leak_norm':float(np.linalg.norm(jp@projector))})
    metrics['offline_nullspace_feasibility']=nullspace
    write_json(out/f'{key}_metrics.json',metrics)
    return metrics


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'results/cartesian_outer_loop/offline_coupling_analysis_20261112')
    args=parser.parse_args();out=args.output;out.mkdir(parents=True,exist_ok=False)
    model_path=ROOT/'generated/v10_bimanual_stock_gravity.urdf'
    model=SerialChainKinematics.from_urdf_file(model_path,'right')
    report={};datasets={};manifest={}
    with PdfPages(out/'analysis_figures.pdf') as pdf:
        for key,(source,title,rate) in RUNS.items():
            path=ROOT/source;manifest[source]=hashlib.sha256(path.read_bytes()).hexdigest()
            print('Analyze:',key,flush=True)
            d=load_run(path,model);datasets[key]=d;plot_run(key,title,d,out,pdf)
            report[key]=analyze(key,d,rate,model,out,pdf)
        fig,axs=plt.subplots(4,1,figsize=(11,11),sharex=True)
        for key,color in [('rate002','tab:orange'),('rate001','tab:blue')]:
            d=datasets[key];t=d['t'];start=(t>=10)&(t<12);p0=d['pos'][start].mean(axis=0)
            axs[0].plot(t,(d['pos'][:,1]-p0[1])*1000,color=color,label=key)
            axs[1].plot(t,(d['pos'][:,2]-p0[2])*1000,color=color,label=key)
            axs[2].plot(t,d['norm']*1000,color=color,label=key)
            axs[3].plot(t,np.degrees(np.linalg.norm(d['drift'],axis=1)),color=color,label=key)
        d=datasets['rate001'];axs[0].plot(d['t'],(d['ref'][:,1]-d['ref'][0,1])*1000,'k--',label='Reference Y')
        axs[0].set_title('Descriptive comparison only: actual starts and correction history differ')
        for ax,label in zip(axs,['Y displacement (mm)','Z from own start (mm)','3D tracking error (mm)','Orientation from own start (deg)']):ax.set_ylabel(label);ax.grid(alpha=.25);ax.legend(fontsize=8)
        axs[-1].set_xlabel('Elapsed time (s)');phases(axs);save(fig,out/'rate_comparison.png',pdf)
    # Start-state differences explicitly forbid a strict causal gain percentage.
    a,b=report['rate002'],report['rate001']
    comparison={'actual_initial_difference_rad':np.array(b['initial_actual_q'])-a['initial_actual_q'],
                'initial_correction_difference_rad':np.array(b['initial_correction'])-a['initial_correction'],
                'strictly_matched_within_003rad':bool(np.max(np.abs(np.array(b['initial_actual_q'])-a['initial_actual_q']))<.003),
                'no_causal_percentage_or_independent_repeatability_claim':True}
    write_json(out/'analysis.json',{'runs':report,'comparison_limitations':comparison})
    write_json(out/'manifest.json',{'offline_only':True,'hardware_IO':False,'control_changes':False,
                                  'raw_sources_sha256':manifest,'URDF_sha256':hashlib.sha256(model_path.read_bytes()).hexdigest(),
                                  'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                                  'definitions':'SI internally; base openarm_body_link0; target from current q_ff; signed error ref-actual; full 1s dwell; raw CSV unsmoothed; orientations are SO(3) rotation vectors, not Euler angles.'})
    print(out,flush=True)

if __name__=='__main__':main()
