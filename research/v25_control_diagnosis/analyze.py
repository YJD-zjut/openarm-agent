#!/usr/bin/env python3
"""Read-only recorded-control diagnosis. No ROS nodes, CAN or actuator imports."""
import argparse,csv,json,hashlib,sys
from pathlib import Path
import numpy as np
import yaml
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics


def load(p):
    rows=list(csv.DictReader(p.open()))
    return {k:np.array([r[k] for r in rows],float) for k in rows[0] if k not in ('mode','task_space')}
def seven(d,prefix):return np.column_stack([d[f'{prefix}{j}'] for j in range(1,8)])
def stats(x):return {'min':float(np.min(x)),'max':float(np.max(x)),'mean':float(np.mean(x)),'last':float(x[-1])}
def save_json(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--data',type=Path,default=Path('/home/yjd/RUA-experiments/grasp'));ap.add_argument('--output',type=Path,default=ROOT/'docs/v25_control_diagnosis');args=ap.parse_args();out=args.output;out.mkdir(parents=True,exist_ok=True)
    cases=[('top_failed',args.data/'v25_e1_interface_fixed_005_20261210','continuation_be7beab5217743bcb247e8beb5b952a5'),('oblique_success_v25',args.data/'v25_e1_working_calibration_002_20261210','continuation_aef0a2ede6224f499ba5d8d0e7a4a85a'),('oblique_success_v241',args.data/'v241_grasp_002_20261210','continuation_111a8727b53d4eabb9da4ac8f9b5406e')]
    model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
    all_metrics={};plotdata={};manifest=[]
    def artifact(directory,name):
        direct=directory/name
        if direct.exists():return direct
        index=args.data.parent/'analysis/v25_visual_align_failure_005_20261210/RAW_DATA_INDEX.json'
        if index.exists():
            for item in json.loads(index.read_text()):
                if item['path'].endswith(directory.name+'/'+name):
                    return args.data.parent/item['repository_path']
        return direct
    for label,base,identity in cases:
        candidates=list(base.glob(f'**/{identity}-correction-0/motion.csv'));assert len(candidates)==1,(label,candidates)
        motion=candidates[0];directory=motion.parent;d=load(motion);ref=load(artifact(directory,'reference.csv'))
        params=yaml.safe_load(artifact(directory,'bound.yaml').read_text())['cartesian_position_outer_loop']['ros__parameters']
        onset=params['terminal_settle_after_s'];t=d['elapsed_s'];hold=d['reference_time_s']>=onset
        q=seven(d,'q_actual');qref=seven(d,'q_ref');cmd=seven(d,'q_cmd');pub=seven(d,'q_published');corr=seven(d,'correction');damp=seven(d,'damping');velocity=seven(d,'dq_actual')
        xyz=np.column_stack([d[f'p{a}_actual'] for a in 'xyz']);xyzref=np.column_stack([d[f'p{a}_ref'] for a in 'xyz']);e=xyzref-xyz;err=np.linalg.norm(e,axis=1)*1000
        orient=d['orientation_rad']*180/np.pi
        jacs=np.array([model.numerical_jacobian(v) for v in q]);weighted=jacs.copy();weighted[:,3:,:]*=.08
        sv=np.linalg.svd(weighted,compute_uv=False);condition=sv[:,0]/sv[:,-1]
        pos_sv=np.linalg.svd(jacs[:,:3,:],compute_uv=False)
        # Exact selected Python FK is checked against actual C++ KDL log fields.
        fk=np.array([model.forward(v) for v in q]);fkr=np.array([model.forward(v) for v in qref])
        fkdiff=np.linalg.norm(fk[:,:3,3]-xyz,axis=1)*1000
        rot=np.column_stack([d[f'rotation_error_{a}_rad'] for a in 'xyz'])
        taskerr=np.column_stack([e,.08*rot]);delta=np.array([w.T@np.linalg.solve(w@w.T+.02**2*np.eye(6),v) for w,v in zip(weighted,taskerr)])
        scales=np.ones(len(t));cap=.08;rate=params['correction_rate_rad_s'];limiter_joint=[]
        for i in range(1,len(t)):
            lim=np.ones(7);prev=corr[i-1];dt=t[i]-t[i-1]
            for j in range(7):
                if delta[i,j]:lim[j]=min(1,rate*dt/abs(delta[i,j]),max(0,cap-np.sign(delta[i,j])*prev[j])/abs(delta[i,j]))
            scales[i]=lim.min();limiter_joint.append(int(lim.argmin()+1))
        contribution=jacs[:,:3,:]*(qref-q)[:,None,:]*1000
        terminal_indices=np.where(hold)[0];imin=terminal_indices[np.argmin(err[hold])];imax=terminal_indices[np.argmax(err[hold])]
        after=np.arange(imin,len(t));ipeak=after[np.argmax(err[after])]
        events={}
        for name,i in [('hold_start',terminal_indices[0]),('minimum_error',imin),('maximum_error',imax),('peak_after_minimum',ipeak),('final',len(t)-1)]:
            events[name]={'index':int(i),'t_s':float(t[i]),'position_error_mm':float(err[i]),'xyz_error_mm':(e[i]*1000).tolist(),'orientation_deg':float(orient[i]),'q_ref_rad':qref[i].tolist(),'q_actual_rad':q[i].tolist(),'q_cmd_rad':cmd[i].tolist(),'correction_rad':corr[i].tolist(),'damping_rad':damp[i].tolist(),'jacobian_position_contribution_mm':contribution[i].T.tolist()}
        threshold=(err<=3)&(orient<=1)&(np.max(abs(velocity),axis=1)<=.12)
        longest=0;begin=None
        for i in terminal_indices:
            if threshold[i]:
                if begin is None:begin=t[i]
                longest=max(longest,t[i]-begin)
            else:begin=None
        perjoint=[]
        for j in range(7):
            perjoint.append({'joint':j+1,'nominal_minus_actual_rad':stats((qref-q)[hold,j]),'command_minus_actual_rad':stats((cmd-q)[hold,j]),'published_minus_actual_rad':stats((pub-q)[hold,j]),'correction_rad':stats(corr[hold,j]),'dynamic_correction_since_seed_rad':float(corr[-1,j]-corr[0,j]),'hold_correction_change_rad':float(corr[-1,j]-corr[terminal_indices[0],j]),'max_adjacent_actual_jump_rad':float(np.max(abs(np.diff(q[hold,j])))),'max_adjacent_published_jump_rad':float(np.max(abs(np.diff(pub[hold,j])))),'nominal_limit_margin_rad':float(np.min(np.minimum(qref[:,j]-model.lower_bounds[j],model.upper_bounds[j]-qref[:,j]))),'final_position_contribution_mm':contribution[-1,:,j].tolist()})
        # CAN samples stay separate; match only preceding received records by
        # host wall clock. Ages are retained; no fabricated synchronous sample.
        canfile=artifact(directory,'guard/receiver/raw_can.jsonl');canmetrics={};canout={}
        if canfile.exists():
            rows=[json.loads(l) for l in canfile.open()];wall=d['wall_ns'];canout['wall_ns']=wall
            for kind in ('command','actual'):
                for j in range(1,8):
                    values=[r for r in rows if r.get('kind')==kind and r.get('joint')==j and r.get('host_wall_ns')]
                    times=np.array([r['host_wall_ns'] for r in values],np.int64);ix=np.searchsorted(times,wall,side='right')-1;valid=ix>=0;ix=np.maximum(ix,0);age=(wall-times[ix])/1e9
                    matched={k:np.array([r['decoded'].get(k,np.nan) for r in values])[ix] for k in ('q','v','effort','ff','kp','kd')}
                    for key,arr in matched.items():canout[f'{kind}_{j}_{key}']=arr
                    canout[f'{kind}_{j}_age_s']=age
                    m=valid&hold&(age<=.1)
                    canmetrics[f'{kind}_{j}']={'hold_samples_matched':int(m.sum()),'host_receive_age_s':stats(age[m]),**{k:stats(v[m]) for k,v in matched.items() if np.isfinite(v[m]).all()}}
                    if kind=='command':canmetrics[f'{kind}_{j}']['preceding_wire_minus_current_published_rad']=stats((matched['q']-pub[:,j-1])[m])
            cols=list(canout)
            with (out/f'{label}_can_matched.csv').open('w') as f:
                w=csv.writer(f,lineterminator="\n");w.writerow(cols);w.writerows(zip(*[canout[k] for k in cols]))
        metric={'motion_csv':str(motion),'bound_yaml':params,'records':len(t),'recorded_control_s':float(t[-1]),'motion_reference_s':onset,'hold_samples':int(hold.sum()),'hold_recorded_s':float(t[-1]-onset),'hold_position_mm':stats(err[hold]),'hold_orientation_deg':stats(orient[hold]),'position_pass_count':int((hold&(err<=3)).sum()),'all_terminal_conditions_pass_count':int((hold&threshold).sum()),'longest_consecutive_within_s':float(longest),'saturated_count':int(d['saturated'].sum()),'fk_vs_cpp_log_max_mm':float(fkdiff.max()),'hold_weighted_jacobian_condition':stats(condition[hold]),'hold_weighted_sigma_min':stats(sv[hold,-1]),'hold_translation_sigma_min':stats(pos_sv[hold,-1]),'minimum_correction_cap_headroom_rad':float(cap-np.max(abs(corr))),'hold_integrator_active_fraction':float(np.mean(((err>params['deadband_mm'])|(orient>2))[hold])),
            'hold_reconstructed_rate_or_cap_limited_fraction_when_active':float(np.mean(scales[hold&((err>params['deadband_mm'])|(orient>2))]<.999)),'hold_unscaled_dls_peak_rad':float(np.max(abs(delta[hold]))),'hold_correction_max_increment_rad':float(np.max(abs(np.diff(corr[hold],axis=0)))),'command_identity_max_residual_rad':float(np.max(abs(cmd-(qref+corr-damp)))),'position_linearization_residual_max_mm':float(np.max(np.linalg.norm(contribution.sum(axis=2)-e*1000,axis=1))),'per_joint':perjoint,'events':events,'can_matching':canmetrics,'hold_jump_events':[{'joint':j+1,'t_s':float(t[k]),'actual_increment_rad':float(q[k,j]-q[k-1,j]),'command_increment_rad':float(cmd[k,j]-cmd[k-1,j])} for j in range(7) for k in sorted(terminal_indices[terminal_indices>0],key=lambda k:abs(q[k,j]-q[k-1,j]),reverse=True)[:3]],'missing':['No external TCP metrology','No calibrated friction/static load measurement','No motor internal saturation/current-loop signal']}
        metric['hold_xyz_error_mm']={a:stats(e[hold,i]*1000) for i,a in enumerate('xyz')}
        metric['hold_rotation_error_rad']={a:stats(rot[hold,i]) for i,a in enumerate('xyz')}
        metric['command_joint_margin_min_rad']=np.min(np.minimum(cmd-model.lower_bounds,model.upper_bounds-cmd),axis=0).tolist()
        all_metrics[label]=metric;plotdata[label]=(d,hold,err,orient,condition,qref,q,cmd,corr,pub)
        for p in [motion,artifact(directory,'reference.csv'),artifact(directory,'bound.yaml'),artifact(directory,'correction_binding.json'),canfile]:
            if p.exists():manifest.append({'path':str(p),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
        columns={'t_s':t,'terminal_hold':hold.astype(int),'position_error_mm':err,'orientation_error_deg':orient,'weighted_condition':condition,'weighted_sigma_min':sv[:,-1],'reconstructed_limiter_scale':scales}
        for axis,a in enumerate('xyz'):
            columns['error_'+a+'_mm']=e[:,axis]*1000
            columns['rotation_error_'+a+'_rad']=rot[:,axis]
        for j in range(7):
            for n,v in [('nominal_minus_actual',qref-q),('command_minus_actual',cmd-q),('correction',corr),('published',pub),('actual',q)]:columns[f'{n}_J{j+1}_rad']=v[:,j]
        with (out/f'{label}_analysis.csv').open('w') as f:
            w=csv.writer(f,lineterminator="\n");w.writerow(columns);w.writerows(zip(*columns.values()))
    for label,(d,h,err,orient,condition,qref,q,cmd,corr,pub) in plotdata.items():
        t=d['elapsed_s'];onset=all_metrics[label]['motion_reference_s']
        fig,axes=plt.subplots(3,1,figsize=(11,8))
        for axis,a in enumerate('xyz'):
            axes[axis].plot(t,d['p'+a+'_ref']*1000,label='reference');axes[axis].plot(t,d['p'+a+'_actual']*1000,label='encoder FK actual');axes[axis].axvline(onset,color='grey',ls=':');axes[axis].set_ylabel(a+' (mm)');axes[axis].grid();axes[axis].legend()
        fig.tight_layout();fig.savefig(out/f'{label}_tcp_path.png',dpi=140);plt.close(fig)
        if label=='top_failed':
            fig,axes=plt.subplots(4,3,figsize=(14,12))
            matched=np.genfromtxt(out/f'{label}_can_matched.csv',delimiter=',',names=True)
            for col,j in enumerate([0,2,3]):
                axes[0,col].plot(t[h],(q[h,j]-q[h,j][0])*1000,label='actual displacement');axes[0,col].plot(t[h],(cmd[h,j]-cmd[h,j][0])*1000,label='command displacement')
                axes[1,col].plot(t[h],corr[h,j]*1000,label='total compensation');axes[1,col].plot(t[h],(cmd-q)[h,j]*1000,label='command - actual')
                axes[2,col].plot(t[h],matched[f'command_{j+1}_ff'][h],label='CAN FF');axes[2,col].plot(t[h],matched[f'actual_{j+1}_effort'][h],label='motor effort report')
                axes[3,col].plot(t[h],err[h],label='TCP position norm');axes[0,col].set_title(f'J{j+1}')
                for row,unit in enumerate(['Relative angle (mrad)','Angle (mrad)','Reported torque (Nm)','TCP error (mm)']):axes[row,col].set_ylabel(unit);axes[row,col].grid();axes[row,col].legend(fontsize=7)
            fig.tight_layout();fig.savefig(out/'failed_hold_joint_load.png',dpi=150);plt.close(fig)
    save_json(out/'metrics.json',all_metrics);save_json(out/'source_manifest.json',manifest)
    fig,axes=plt.subplots(3,2,figsize=(13,10))
    for label,(d,h,*_) in plotdata.items():
        tau=d['elapsed_s']-all_metrics[label]['motion_reference_s']
        for i,a in enumerate('xyz'):
            axes[i,0].plot(tau,(d['p'+a+'_ref']-d['p'+a+'_actual'])*1000,label=label)
            axes[i,1].plot(tau,d['rotation_error_'+a+'_rad']*180/np.pi,label=label)
    for i,a in enumerate('xyz'):
        axes[i,0].set_ylabel(a+' position error (mm)');axes[i,1].set_ylabel(a+' rotation error (deg)')
        for ax in axes[i]:ax.axvline(0,color='grey',ls=':');ax.grid();ax.legend(fontsize=6)
    fig.tight_layout();fig.savefig(out/'six_axis_error_comparison.png',dpi=140);plt.close(fig)
    fig,axes=plt.subplots(3,1,figsize=(11,10))
    for name,(d,h,e,o,c,*_) in plotdata.items():
        t=d['elapsed_s'];onset=all_metrics[name]['motion_reference_s']
        axes[0].plot(t-onset,e,label=name);axes[1].plot(t-onset,o,label=name);axes[2].plot(t-onset,c,label=name)
    axes[0].axhline(3,color='k',ls='--');axes[1].axhline(1,color='k',ls='--')
    for ax,y in zip(axes,['Position error (mm)','Orientation error (deg)','Weighted J condition']):ax.set_ylabel(y);ax.axvline(0,color='grey',ls=':');ax.grid();ax.legend(fontsize=8)
    axes[-1].set_xlabel('Seconds relative to nominal motion end (hold starts at 0)');fig.tight_layout();fig.savefig(out/'trajectory_comparison.png',dpi=150);plt.close(fig)
    for label,(d,hold,e,o,c,qr,q,cmd,corr,pub) in plotdata.items():
        fig,axes=plt.subplots(7,2,figsize=(14,15));t=d['elapsed_s'];onset=all_metrics[label]['motion_reference_s']
        received_wire=np.genfromtxt(out/f'{label}_can_matched.csv',delimiter=',',names=True)
        for j in range(7):
            axes[j,0].plot(t,qr[:,j],label='nominal');axes[j,0].plot(t,q[:,j],label='actual');axes[j,0].plot(t,cmd[:,j],label='command');axes[j,0].plot(t,pub[:,j],ls=':',label='published');axes[j,0].plot(t,received_wire[f'command_{j+1}_q'],ls='--',label='wire (preceding CAN receive)');axes[j,0].set_ylabel(f'J{j+1} rad')
            axes[j,1].plot(t,(qr-q)[:,j],label='nominal - actual');axes[j,1].plot(t,(cmd-q)[:,j],label='command - actual');axes[j,1].plot(t,corr[:,j],label='total compensation')
            for ax in axes[j]:ax.axvline(onset,color='grey',ls=':');ax.grid();ax.legend(fontsize=6)
        fig.suptitle(label+' | Reference, compensation and tracking are distinct');fig.tight_layout();fig.savefig(out/f'{label}_joint_curves.png',dpi=130);plt.close(fig)
    print(json.dumps({k:{x:m[x] for x in ('records','motion_reference_s','hold_samples','hold_position_mm','hold_orientation_deg','position_pass_count','hold_weighted_jacobian_condition','minimum_correction_cap_headroom_rad','hold_reconstructed_rate_or_cap_limited_fraction_when_active')} for k,m in all_metrics.items()},indent=2))
if __name__=='__main__':main()
