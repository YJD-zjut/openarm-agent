"""Bounded Agent-selected closure using existing gripper action; arm commands forbidden."""
import argparse,json,math,time
from pathlib import Path
import rclpy
from slow_gripper_action import SlowGripperAction,GripperStepResult
from control_msgs.action import GripperCommand
from left_can_receiver_process import Receiver
from cartesian_outer_passive_guard import check_snapshot

def admit(answer):
    if answer.get('next_skill')!='grasp' or answer.get('grasp_ready') is not True or answer.get('concrete_blockers')!=[]:
        raise ValueError('Agent did not admit closure')

class GuardedClosure(SlowGripperAction):
    def __init__(self,receiver,expected):
        super().__init__('right',.012,3.,6.,32,.03,True,.0005,3)
        self.continuation=False;self.armed=False;self.expected=expected;self.receiver=receiver;self.anchor=None;self.fault=None;self.last_tick=time.monotonic();self.goal=None;self.cancel_sent=False;self.events=[];self.recovery=False
        self.first_goal_issued_unix_ns=None
        self.timer=self.create_timer(.01,self.check)
    def check(self):
        now=time.monotonic()
        try:
            if self.armed and now-self.last_tick>.06:raise RuntimeError('60ms parent scheduling gate')
            self.last_tick=now
            snap=self.receiver.snapshot();ok,refs=check_snapshot(snap,time.monotonic())
            if not ok:raise RuntimeError('passive CAN gate: '+str(snap.get('fault')))
            if self.anchor:
                if refs!=self.anchor['refs']:raise RuntimeError('arm reference changed during closure')
            if self.current_received_at and now-self.current_received_at>.5:raise RuntimeError('finger feedback stale')
        except RuntimeError as exc:
            if self.fault is None:self.fault=str(exc);self.events.append({'t':now,'fault':self.fault})
        if self.fault and self.goal and not self.cancel_sent and not self.recovery:
            self.goal.cancel_goal_async();self.cancel_sent=True
    def pause(self,duration):
        end=time.monotonic()+duration
        while time.monotonic()<end:
            rclpy.spin_once(self,timeout_sec=.01)
            if self.fault and not self.recovery:raise RuntimeError(self.fault)
    def send_goal(self,position):
        if self.fault and not self.recovery:return GripperStepResult(ok=False)
        goal=GripperCommand.Goal();goal.command.position=float(position);goal.command.max_effort=self.max_effort
        if self.first_goal_issued_unix_ns is None:self.first_goal_issued_unix_ns=time.time_ns()
        future=self.client.send_goal_async(goal)
        rclpy.spin_until_future_complete(self,future,timeout_sec=2.)
        if not future.done() or future.result() is None or not future.result().accepted:return GripperStepResult(ok=False)
        self.goal=future.result();self.cancel_sent=False;result_future=self.goal.get_result_async()
        rclpy.spin_until_future_complete(self,result_future,timeout_sec=2.)
        if not result_future.done() or result_future.result() is None:
            cancel=self.goal.cancel_goal_async();rclpy.spin_until_future_complete(self,cancel,timeout_sec=2.);self.goal=None
            return GripperStepResult(ok=False)
        wrapped=result_future.result();self.goal=None;result=wrapped.result
        return GripperStepResult(ok=wrapped.status==4,position=float(result.position),effort=float(result.effort),stalled=bool(result.stalled),reached_goal=bool(result.reached_goal))
    def stop_hold(self,reason):
        self.recovery=True
        try:return self.hold_measured_after_stop(reason)
        finally:self.recovery=False
    def run_once(self):
        if not self.client.wait_for_server(timeout_sec=5.):raise RuntimeError('gripper action unavailable')
        start=self.wait_for_current_position();self.last_tick=time.monotonic();self.armed=True;self.pause(.5)
        if not self.continuation and not .040<=start<=.044:raise RuntimeError('gripper not verified open')
        snap=self.receiver.snapshot();ok,refs=check_snapshot(snap,time.monotonic())
        if not ok or self.fault:raise RuntimeError('preflight failed')
        self.anchor={'refs':refs,'actual':[snap['latest'][f'actual_{j}'][1]['q'] for j in range(1,8)]}
        last=start;stagnant=0
        try:
            for idx in range(1,self.steps+1):
                self.check()
                if self.fault:raise RuntimeError(self.fault)
                target=start+(self.target_position-start)*idx/self.steps
                result=self.send_goal(target);self.events.append({'step':idx,'target':target,'result':vars(result),'t':time.monotonic()})
                if self.fault or not result.ok:raise RuntimeError(self.fault or 'action outcome unconfirmed')
                if result.position is None or not math.isfinite(result.position):raise RuntimeError('invalid action position')
                stagnant=stagnant+1 if abs(result.position-last)<=self.position_epsilon else 0;last=result.position
                if result.stalled or stagnant>=self.stagnant_steps:
                    held=self.stop_hold('reported_stall' if result.stalled else 'stagnant_feedback')
                    self.last_outcome={'state':'contact_candidate' if held else 'blocked_or_unconfirmed','retained_target_replaced':held,'grasp_confirmed':False,'force_limited':False};return held
                self.pause(self.duration/self.steps+self.settle_time)
            held=self.stop_hold('close_sequence_finished')
            self.last_outcome={'state':'contact_or_empty_close_unconfirmed','retained_target_replaced':held,'grasp_confirmed':False,'force_limited':False};return held
        except RuntimeError as exc:
            held=self.stop_hold(str(exc));self.last_outcome={'state':'execution_unconfirmed','reason':str(exc),'retained_target_replaced':held,'grasp_confirmed':False};return False

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--decision',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--execute',action='store_true');ap.add_argument('--resume-zero-command-preflight',type=Path);ap.add_argument('--continue-from',type=Path);a=ap.parse_args()
    d=json.loads(a.decision.read_text());admit(d['answer'])
    if not a.execute:print(json.dumps({'admitted':True,'target_position':.012,'duration':6,'steps':32,'motion':False}));return
    if not a.continue_from and time.time()-a.decision.stat().st_mtime>300:raise ValueError('decision older than finite execution window')
    evidence=json.loads((a.decision.parent/'evidence.json').read_text());expected=evidence['current']['actual_joint_rad']
    # Global per-observation claim survives output-directory changes.
    import hashlib
    key=hashlib.sha256(a.decision.read_bytes()).hexdigest();claims=Path('logs/agent_closure_claims');claims.mkdir(exist_ok=True)
    claim=claims/(key+'.json')
    if a.continue_from:
        prior=json.loads((a.continue_from/'outcome.json').read_text())
        if prior.get('guard_fault')!='arm static displacement reached 0.003rad' or prior.get('outcome',{}).get('retained_target_replaced') is not True:raise ValueError('not the user-authorized stopped closure')
        completed=sum('step' in e for e in prior['events'])
        with (claims/(key+'_user_authorized_continuation.json')).open('x') as f:json.dump({'prior':str(a.continue_from),'decision':str(a.decision),'user_instruction':'remove 0.003rad condition and continue closure','completed_steps':completed,'issued_unix_ns':time.time_ns()},f)
    elif a.resume_zero_command_preflight:
        prior=json.loads((a.resume_zero_command_preflight/'outcome.json').read_text())
        if not claim.exists() or prior.get('anchor') is not None or prior.get('outcome') is not None or any('step' in e for e in prior['events']):raise ValueError('not a zero-command preflight failure')
        rows=[json.loads(l) for l in (a.resume_zero_command_preflight/'receiver/raw_can.jsonl').open()]
        wire={r['data'] for r in rows if r['id']==8}
        if len(wire)!=1:raise ValueError('preflight gripper wire not fixed')
        with (claims/(key+'_zero_command_preflight_resume.json')).open('x') as f:json.dump({'prior':str(a.resume_zero_command_preflight),'decision':str(a.decision),'issued_unix_ns':time.time_ns()},f)
    else:
        with claim.open('x') as f:json.dump({'decision':str(a.decision),'issued_unix_ns':time.time_ns()},f)
    a.output.mkdir(parents=True,exist_ok=False);rclpy.init();receiver=Receiver(a.output/'receiver',bus='can0');node=GuardedClosure(receiver,expected);ok=False
    if a.continue_from:
        node.continuation=True;node.steps=32-completed;node.duration=6.*node.steps/32
    try:
        # Receiver acquisition finishes before any action command.
        limit=time.monotonic()+1
        while time.monotonic()<limit:
            try:
                snap=receiver.snapshot();ready,_=check_snapshot(snap,time.monotonic())
                if ready:break
            except RuntimeError:pass
            time.sleep(.01)
        else:raise RuntimeError('full seven-joint passive preflight acquisition failed')
        node.last_tick=time.monotonic();ok=node.run_once()
    finally:
        report={'ok':ok,'outcome':node.last_outcome,'guard_fault':node.fault,'arm_commands':0,'automatic_retry':False,'events':node.events,'anchor':node.anchor,'finger_final_m':node.current_position}
        prior=d.get('original_task_request',{}).get('prior_stage_completed_unix_ns')
        report['timing']={'first_goal_issued_unix_ns':node.first_goal_issued_unix_ns,'finished_unix_ns':time.time_ns(),
            'prior_stage_completed_unix_ns':prior,'prior_receipt_to_first_closure_goal_s':(node.first_goal_issued_unix_ns-prior)/1e9 if prior and node.first_goal_issued_unix_ns else None}
        (a.output/'outcome.json').write_text(json.dumps(report,indent=2));receiver.close();node.destroy_node();rclpy.shutdown();print(json.dumps(report,indent=2))
    if not ok:raise SystemExit(1)
if __name__=='__main__':main()
