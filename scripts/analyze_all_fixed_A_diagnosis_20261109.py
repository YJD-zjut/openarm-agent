"""All archived A trials: phase-resolved diagnostics; no robot or camera I/O."""
import argparse,hashlib,json,sys
from pathlib import Path
import numpy as np
import PyKDL as kdl
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from calibration.homing_hardware import make_gravity_chain
PHASES=['initial_hold','x_out','x_out_hold','x_back','x_back_hold','y_out','y_out_hold','y_back','y_back_hold']

def corr(x,y):
    return float(np.corrcoef(x,y)[0,1]) if len(x)>2 and np.std(x)>1e-8 and np.std(y)>1e-8 else None

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);args=ap.parse_args()
    chain=make_gravity_chain(ROOT/'generated/v10_bimanual_stock_gravity.urdf');solver=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81))
    def gravity(q):
        qa,tau=kdl.JntArray(7),kdl.JntArray(7)
        for j in range(7):qa[j]=float(q[j])
        assert solver.JntToGravity(qa,tau)>=0
        return np.array([tau[j] for j in range(7)])
    trials=[];inventory=[];allholds=[]
    for path in sorted((ROOT/'logs').glob('*/execution.json')):
        try:e=json.loads(path.read_text())
        except Exception:continue
        c=e.get('conditions',{})
        if c.get('phase_schema')!=PHASES:continue
        mp=path.parent/'metrics.json';record={'name':path.parent.name,'completed':e.get('completed'),'fault':e.get('fault'),'metrics_available':mp.exists()};inventory.append(record)
        if not mp.exists():continue
        m=json.loads(mp.read_text());samples=m['snapshots'];condition={k:c.get(k) for k in ['trajectory_sha256','library_sha256','controller_config_sha256','urdf_sha256','payload','gravity_config','mit_gain_codes','right_J2_Kp_nominal','right_J3_Kp_nominal','operating_policy','z_metric_policy']};key=hashlib.sha256(json.dumps(condition,sort_keys=True).encode()).hexdigest()
        trial={**record,'group':key,'conditions':condition,'source_sha256':m.get('source_sha256'),'phases':{},'direction_pairs':[],'velocity_codec_corrected_joints':[]}
        # Older snapshots may have VMAX8; identify zero-code quantization before correcting velocity only.
        for j in (2,3):
            v=np.median([s['command_velocity_rad_s'][j] for s in samples])
            if abs(v+8/4095)<1e-8:
                trial['velocity_codec_corrected_joints'].append(j+1)
                for s in samples:
                    for field in ['command_velocity_rad_s','actual_velocity_rad_s']:s[field][j]*=1.25
            else:assert abs(v+10/4095)<1e-8,(record['name'],j,v)
        for phase in PHASES:
            a=[s for s in samples if s['phase']==phase]
            if not a:continue
            t=np.array([s['t'] for s in a]);q=np.array([s['actual_rad'] for s in a]);ref=np.array([s['command_rad'] for s in a]);err=ref-q
            ff=np.array([s['feedforward_sdk'] for s in a]);kp=np.array([s['kp'] for s in a]);kd=np.array([s['kd'] for s in a]);v=np.array([s['actual_velocity_rad_s'] for s in a]);vr=np.array([s['command_velocity_rad_s'] for s in a]);eff=np.array([s['reported_effort_sdk'] for s in a]);pred=kp*err+kd*(vr-v)+ff
            weights=np.diff(t,append=t[-1]);rmse=np.sqrt(np.average(err**2,axis=0,weights=weights)) if weights.sum() else abs(err[-1])
            item={'duration_sec':float(t[-1]-t[0]),'rmse_rad':rmse.tolist(),'max_abs_error_rad':np.max(abs(err),axis=0).tolist(),'max_abs_reported_v_rad_s':np.max(abs(v),axis=0).tolist(),'max_snapshot_gap_sec':float(max(np.diff(t),default=0)),'max_abs_ff_sdk':np.max(abs(ff),axis=0).tolist(),'max_abs_predicted_total_sdk':np.max(abs(pred),axis=0).tolist(),'max_abs_feedback_effort_sdk':np.max(abs(eff),axis=0).tolist(),'effort_prediction_MAE_sdk':np.mean(abs(pred-eff),axis=0).tolist(),'all_states1':all(s['motor_states']==[1]*7 for s in a)}
            if phase in m['phases']:
                item['joint_response']=m['phases'][phase].get('joint_response');item['latency_spread_sec']=m['phases'][phase].get('observable_latency_spread_sec');item['tcp']=m['phases'][phase].get('tcp')
            if phase.endswith('hold') and t[-1]-t[0]>=10:
                late=t>=t[-1]-2;early=t<=t[0]+2;tail=t>=t[-1]-10
                qa=q[late].mean(axis=0);qr=ref[late].mean(axis=0);g=gravity(qa);p=(kp*err)[late].mean(axis=0);f=ff[late].mean(axis=0)
                item['hold']={'reference_rad':qr.tolist(),'actual_rad':qa.tolist(),'error_rad':err[late].mean(axis=0).tolist(),'initial2s_error_rad':err[early].mean(axis=0).tolist(),'late_minus_early_error_rad':(err[late].mean(axis=0)-err[early].mean(axis=0)).tolist(),'last10s_actual_span_rad':np.ptp(q[tail],axis=0).tolist(),'model_gravity_unscaled_sdk':g.tolist(),'P_sdk':p.tolist(),'FF_sdk':f.tolist(),'FF_minus_0p75_model_gravity_sdk':(f-.75*g).tolist(),'P_plus_FF_minus_model_gravity_sdk':(p+f-g).tolist(),'effort_sdk':eff[late].mean(axis=0).tolist(),'model_missing_gravity_equivalent_error_rad':(.25*g/kp[late].mean(axis=0)).tolist()}
                if e.get('completed'):allholds.append({'trial':record['name'],'group':key,'phase':phase,**item['hold']})
            trial['phases'][phase]=item
        # Same reference on forward/return motion, matched by progress, preserve direction and offset.
        for axis in ['x','y']:
            out=[s for s in samples if s['phase']==axis+'_out'];back=[s for s in samples if s['phase']==axis+'_back']
            if len(out)<5 or len(back)<5:continue
            for fraction in [.25,.5,.75]:
                so=min(out,key=lambda s:abs((s['t']-out[0]['t'])/(out[-1]['t']-out[0]['t'])-fraction));sb=min(back,key=lambda s:abs((s['t']-back[0]['t'])/(back[-1]['t']-back[0]['t'])-(1-fraction)))
                ro,rb=np.array(so['command_rad']),np.array(sb['command_rad']);ao,ab=np.array(so['actual_rad']),np.array(sb['actual_rad'])
                trial['direction_pairs'].append({'axis':axis,'progress':fraction,'reference_max_difference_rad':float(max(abs(ro-rb))),'reference_max_difference_limit_rad':.001,'near_reference':bool(max(abs(ro-rb))<=.001),'actual_direction_difference_rad':(ao-ab).tolist(),'error_direction_difference_rad':((ro-ao)-(rb-ab)).tolist(),'model_gravity_difference_sdk':(gravity(ao)-gravity(ab)).tolist()})
        trials.append(trial)
    groups={}
    for h in allholds:groups.setdefault(h['group'],[]).append(h)
    summary=[]
    for group,rows in groups.items():
        joints=[]
        for j in range(7):
            x=np.array([r['model_gravity_unscaled_sdk'][j] for r in rows]);y=np.array([r['P_sdk'][j] for r in rows]);err=np.array([r['error_rad'][j] for r in rows]);res=y-.25*x
            joints.append({'joint':j+1,'hold_error_range_deg':np.degrees([min(err),max(err)]).tolist(),'gravity_range_sdk':[float(min(x)),float(max(x))],'P_range_sdk':[float(min(y)),float(max(y))],'P_minus_missing_gravity_range_sdk':[float(min(res)),float(max(res))],'gravity_vs_P_pearson_descriptive_only':corr(x,y),'late10s_largest_span_rad':max(r['last10s_actual_span_rad'][j] for r in rows)})
        summary.append({'group':group,'trial_names':sorted(set(r['trial'] for r in rows)),'hold_count':len(rows),'joints':joints})
    report={'offline_only':True,'hardware_IO':False,'inventory':inventory,'A_total':len(inventory),'A_complete':sum(bool(t['completed']) for t in inventory),'A_aborted':sum(not bool(t['completed']) for t in inventory),'trials':trials,'hold_group_summaries':summary,'limitations':['Different groups must not be pooled for gain efficacy; initial history and actual starts still require matched group review.','URDF gravity uses existing no-added-payload model, not independently validated true torque.','Small fixed-A pose range and direction/pose covariation prevent unique friction/gravity/limit identification.','Dynamics phase pairing at similar reference is descriptive, not same actual pose or zero-speed identification.','No independent world displacement recorded in the inspected A bags; camera observations required.']}
    with args.output.open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({'A_total':report['A_total'],'complete':report['A_complete'],'aborted':report['A_aborted'],'groups':len(groups),'holds':len(allholds),'velocity_corrected_trials':[t['name'] for t in trials if t['velocity_codec_corrected_joints']]},indent=2))

if __name__=='__main__':main()
