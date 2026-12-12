"""Fixed CLI adapters to existing physical skills. Disabled by the outer executor.

Arguments come from program-produced bundles, never shell text from a model.
No motor policy, thresholds, retiming, retry, or timeout changes are introduced.
"""
import json
from pathlib import Path
import subprocess
import sys


class ExistingCommand:
    def __init__(self, root, directory):
        self.root, self.directory=Path(root),Path(directory)
        self.directory.mkdir(parents=True,exist_ok=True)

    def run(self, argv, result_path, *, context):
        # No subprocess timeout that could silently abandon a still-running motor
        # skill. The existing skill owns its finite execution/stop rules.
        result_path=Path(result_path)
        if result_path.exists() or result_path.is_symlink():
            raise FileExistsError('prior_executor_result_not_reusable')
        name=context['request']['request_id']+'-'+str(len(context['results']))+'-'+Path(result_path).parent.name
        with (self.directory/(name+'.log')).open('x') as stream:
            completed=subprocess.run([str(x) for x in argv],cwd=self.root,
                stdout=stream,stderr=subprocess.STDOUT,check=False)
        if not result_path.exists():
            return {'status':'unknown','error':'executor_result_missing','exit_code':completed.returncode}
        unknown={'status':'unknown','exit_code':completed.returncode}
        try:
            data=json.loads(result_path.read_text())
            if not isinstance(data,dict):raise ValueError('expected_result_object')
            json.dumps(data,allow_nan=False)
        except (OSError,ValueError):
            return {**unknown,'error':'executor_result_invalid'}
        correction=data.get('correction')
        if data.get('guard_fault') is not None or (
                isinstance(correction,dict) and correction.get('guard_fault') is not None):
            return {'status':'aborted','evidence':data,'error':'existing_guard_stop'}
        if completed.returncode!=0:
            return {**unknown,'evidence':data,'error':data.get('error') or 'executor_nonzero_exit'}
        if correction is not None and not isinstance(correction,dict):
            return {**unknown,'error':'invalid_correction_evidence'}
        if data.get('success') is True:return {'status':'succeeded','evidence':data,'exit_code':0}
        return {**unknown,'evidence':data}

    def pose(self, prepared, context):
        out=self.directory/(context['request']['request_id']+'-pose-'+str(len(context['results'])))
        review=json.loads(Path(prepared['review']).read_text())
        review.update(request_id=context['request']['request_id']+':'+str(len(context['results'])),
            trajectory_and_correction_authorized=True,authorization_source='registered whole-skill Agent request')
        admitted=self.directory/(context['request']['request_id']+'-review-'+str(len(context['results']))+'.json')
        admitted.write_text(json.dumps(review,indent=2))
        argv=[sys.executable,self.root/'scripts/execute_moveit_then_pose6d.py',
            '--plan',prepared['plan'],'--goal',prepared['goal'],'--review',admitted,
            '--goal-key',prepared['goal_key'],'--output',out,'--execute']
        if prepared.get('motion_seconds') is not None:argv += ['--motion-seconds',str(prepared['motion_seconds'])]
        if prepared.get('adaptive_timing') is True:argv.append('--adaptive-timing')
        identity=context.get('runtime_identity',context.get('state',{}).get('robot',{}))
        if identity.get('driver_pid') is not None:argv += ['--driver-pid',str(identity['driver_pid'])]
        result=self.run(argv,out/'result.json',context=context)
        guard=out/'guard/outcome.json'
        if guard.exists():
            fault=json.loads(guard.read_text()).get('fault')
            if fault is not None:result.update(status='aborted',guard_fault=fault)
        return result

    def closure(self, prepared, context):
        out=self.directory/(context['request']['request_id']+'-closure')
        argv=[sys.executable,self.root/'scripts/execute_agent_closure_once.py',
              '--decision',prepared['decision'],'--output',out,'--execute']
        result=self.run(argv,out/'outcome.json',context=context)
        # A completed close can end with no evidence of contact.
        evidence=result.get('evidence') or {}
        outcome=evidence.get('outcome')
        if result['status']=='aborted':
            return result
        if (result.get('exit_code')==0 and evidence.get('ok') is True
                and evidence.get('success',True) is True and isinstance(outcome,dict)
                and outcome.get('retained_target_replaced') is True
                and outcome.get('state') in ('contact_candidate','contact_or_empty_close_unconfirmed')):
            result.update(status='succeeded',verdict=outcome['state'])
        else:
            result.update(status='unknown',error=result.get('error') or 'closure_evidence_unconfirmed')
        return result

    def gripper(self, prepared, context):
        """Existing slow-opening skill; completion never implies placement success."""
        name=context['request']['request_id']+'-gripper-'+str(len(context['results']))
        log=self.directory/(name+'.log')
        with log.open('x') as stream:
            completed=subprocess.run([sys.executable,self.root/'scripts/slow_gripper_action.py',
                '--arm-side','right','--target-position',str(prepared['target_position']),
                '--duration',str(prepared['duration']),'--steps',str(prepared['steps'])],
                cwd=self.root,stdout=stream,stderr=subprocess.STDOUT,check=False)
        outcomes=[]
        for line in log.read_text().splitlines():
            try: value=json.loads(line)
            except json.JSONDecodeError: continue
            if isinstance(value,dict): outcomes.append(value)
        outcome=outcomes[-1] if outcomes else {}
        if completed.returncode==0 and outcome.get('state')=='opening_sequence_finished':
            return {'status':'succeeded','evidence':outcome,'artifacts':{'gripper_log':str(log)}}
        return {'status':'unknown','error':'gripper_execution_unconfirmed','evidence':outcome,
                'artifacts':{'gripper_log':str(log)}}


class ExistingActuators:
    """Connect whole-skill stages to existing scripts and frozen correction hooks.

runtime_reader supplies current actual/retained/controller/process identity.
correction is an existing-operation callable built from a prepared bundle; it
must return a structured status. No live defaults or fallback simulation.
"""
    def __init__(self, commands, runtime_reader, correction, plan_validator=None):
        self.commands,self.runtime_reader,self.correction=commands,runtime_reader,correction
        self.plan_validator=plan_validator

    def _feedback(self,result):
        try: return {**result,'robot':self.runtime_reader()}
        except Exception as exc:
            return {**result,'status':'unknown','feedback_error':str(exc)}

    def _forward_to_jtc(self,ctx):
        state=self.runtime_reader();ctx['runtime_identity']=state;controllers=state['controllers']
        if (controllers.get('right_joint_trajectory_controller')=='active'
                and controllers.get('right_forward_position_controller')=='inactive'):
            return {'status':'succeeded'}
        if (controllers.get('right_joint_trajectory_controller')!='inactive'
                or controllers.get('right_forward_position_controller')!='active'):
            return {'status':'failed','error':'existing_retained_handoff_startup_not_ready','motion_commands':0}
        out=self.commands.directory/(ctx['request']['request_id']+'-handoff-'+str(len(ctx['results'])))
        return self.commands.run([sys.executable,self.commands.root/'scripts/handoff_retained_forward_to_jtc.py',
            '--output',out,'--execute'],out/'result.json',context=ctx)

    def open(self,bundle,ctx):return self._feedback(self.commands.gripper(bundle['open'],ctx))
    def pregrasp(self,bundle,ctx):
        if self.plan_validator is not None:
            state={**ctx['state'],'robot':self.runtime_reader()}
            checked=self.plan_validator(bundle['pregrasp'],state)
            if checked['status']!='succeeded':return self._feedback(checked)
        result=self._forward_to_jtc(ctx)
        if result['status']!='succeeded':return self._feedback(result)
        return self._feedback(self.commands.pose(bundle['pregrasp'],ctx))
    def final_approach(self,bundle,ctx):return self._feedback(self.correction(bundle['final_approach'],ctx))
    def close(self,bundle,ctx):
        # Preserve the original explicit Agent closing-admission fields. If the
        # initial whole-skill decision did not provide them, return at a meaningful
        # visual decision boundary; do not infer readiness from FK alone.
        params=ctx['request']['parameters']
        if params.get('grasp_ready') is not True or params.get('concrete_blockers')!=[]:
            return {'status':'uncertain','error':'closing_admission_required',
                'robot':self.runtime_reader(),'artifacts':{'grasp_stage':'AT_CLOSING_REGION'}}
        out=self.commands.directory/(ctx['request']['request_id']+'-closing-admission');out.mkdir()
        actual=self.runtime_reader();msg=actual['full_joint_state']
        names=[f'openarm_right_joint{i}' for i in range(1,8)]
        q=[msg['position'][msg['name'].index(n)] for n in names]
        packet={'answer':{'next_skill':'grasp','grasp_ready':True,'concrete_blockers':[]},
                'original_task_request':ctx['request']}
        path=out/'decision.json';path.write_text(json.dumps(packet,indent=2))
        import os
        stamp=ctx['request'].get('decided_unix_ns')
        if stamp:os.utime(path,ns=(stamp,stamp))
        (out/'evidence.json').write_text(json.dumps({'current':{'actual_joint_rad':q},
            'source':'current runtime reader; closing admission supplied by Agent request'},indent=2))
        return self._feedback(self.commands.closure({'decision':str(path)},ctx))
    def transport(self,bundle,ctx):
        result=self._forward_to_jtc(ctx)
        if result['status']!='succeeded':return self._feedback(result)
        return self._feedback(self.commands.pose(bundle,ctx))
    def place(self,bundle,ctx):
        result=self._forward_to_jtc(ctx)
        if result['status']!='succeeded':return self._feedback(result)
        return self._feedback(self.commands.pose(bundle['placement'],ctx))
    def release(self,bundle,ctx):return self._feedback(self.commands.gripper(bundle['release'],ctx))


class ExistingFrozenCorrection:
    """Freshly bind/recheck the same frozen 6D controller at skill dispatch."""
    def __init__(self,root,directory,model,runtime_reader,*,config,binary,acceptance):
        self.root,self.directory,self.model=Path(root),Path(directory),model
        self.runtime_reader,self.config,self.binary=runtime_reader,Path(config),Path(binary)
        self.acceptance=dict(acceptance)

    def __call__(self,prepared,ctx):
        from types import SimpleNamespace
        import numpy as np
        sys.path.insert(0,str(self.root/'scripts'))
        from execute_moveit_then_pose6d import HardwareHooks
        out=self.directory/(ctx['request']['request_id']+'-correction-'+str(len(ctx['results'])))
        current=self.runtime_reader()
        args=SimpleNamespace(output=out,bridge='http://127.0.0.1:18765',
            motion_seconds=prepared['motion_seconds'],position_tolerance_mm=self.acceptance['position_tolerance_mm'],
            orientation_tolerance_deg=self.acceptance['orientation_tolerance_deg'],
            config=self.config,binary=self.binary,check_live_corridor=True,driver_pid=current['driver_pid'])
        args.adaptive_timing=prepared.get('adaptive_timing',False)
        args.endpoint_hint=prepared.get('endpoint_hint')
        args.verification_lift=prepared.get('verification_lift',False)
        args.prior_stage_completed_unix_ns=ctx['request'].get('prior_stage_completed_unix_ns')
        h=HardwareHooks(args,np.array(prepared['goal']));h.model=self.model;h.retained=current['wire_q']
        try:
            cached=ctx.get('prepared_correction')
            if cached is None or not h.reuse_prepared(cached,current):
                h.prepare(h.goal)
            result=h.correct()
            if result['guard_fault'] is not None:return {'status':'aborted','evidence':result}
            if not result['completed']:return {'status':'unknown','evidence':result}
            obs=h.observe();arrival=h.assess(h.goal,obs)
            return {'status':'succeeded' if arrival['arrived'] else 'uncertain',
                    'evidence':{'correction':result,'arrival':arrival},'artifacts':{'correction':str(out)}}
        except Exception as exc:
            guard=out/'guard/outcome.json'
            if guard.exists() and json.loads(guard.read_text()).get('fault') is not None:
                return {'status':'aborted','error':str(exc),'evidence':json.loads(guard.read_text())}
            return {'status':'unknown','error':str(exc),'artifacts':{'correction':str(out)}}
