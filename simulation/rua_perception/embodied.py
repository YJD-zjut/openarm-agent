"""Serial body feedback exploratory contrast; no changes to planner or controller."""
import argparse
from rua_perception.physical import Sensors, Episode, infer, run, fk
from agent import spec


def touch_summary(pairs):
    names={name for pair in pairs for name in pair[:2]}
    return {side:f'openarm_right_{side}_finger_collision' in names for side in ('left','right')}


class BodySensors(Sensors):
    def measured(self):
        rot=fk(self.d)[:3,:3]
        return dict(sim_time=self.d.time,operation_number=len(self.ops),
                    tcp_axes_in_base={axis:rot[:,i].tolist() for i,axis in enumerate('xyz')},
                    finger_contacts=touch_summary(self.contacts()),
                    source='simulation contact flags at sample; no object identity, force or hold verdict')


def identity_refusal(sim,args):
    return dict(error='operation_identity',dispatched=False,
                supplied_after_operation=args.get('after_operation'),
                last_operation_number=len(sim.ops),sim_time=sim.d.time,
                detail='after_operation must match the last operation number. '
                       'A rejected request does not increment it.')


def base_effect(start,goal):
    # Pure frame expression of the actual planner target or encoder result.
    return dict(frame='base',unit='m',**{
        'delta_'+axis:float(goal[i][3]-start[i][3]) for i,axis in enumerate('xyz')})


class Feedback(Episode):
    sim_class=BodySensors

    def setup(self):
        cfg,api,task,budget=super().setup()
        cfg['condition']='serial-body-feedback-v3'
        api.append(spec('express_translation','只读。按指定快照姿态，将自选位移表达为 Base 分量。当前或历史快照，无规划、无运动。',
                        dict(snapshot_id=dict(type='string'),frame=dict(type='string',enum=['base','tcp']),
                             translation_m=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3)),
                        ['snapshot_id','frame','translation_m']))
        return cfg,api,task,budget

    def call(self,sim,n,a,ev):
        if n=='express_translation':
            sid=a['snapshot_id']
            return dict(**sim.memory.project_translation(sid,a['frame'],a['translation_m']),
                        historical=sim.snap!=sid)
        # Only this exact Sim rejection occurs before an operation is allocated.
        # Never infer non-execution from an arbitrary exception or a stale receipt.
        count=len(sim.ops)
        try:
            result=super().call(sim,n,a,ev)
        except ValueError as error:
            if (str(error)!='operation_identity' or len(sim.ops)!=count
                    or n not in ('execute_robot_action','execute_grasp_attempt','place_on_support')):
                raise
            return identity_refusal(sim,a)
        if n=='check_motion' and result.get('feasible'):
            return dict(**result,nominal_base=base_effect(fk(sim.d),result['goal_tcp']))
        if n=='execute_robot_action' and a.get('action')=='move_relative' and 'body' in result:
            b=result['body']
            result['measured_base']=base_effect(b['start_tcp'],b['end_tcp'])
        if n in ('get_robot_snapshot','get_robot_state','execute_robot_action',
                 'execute_grasp_attempt','place_on_support'):
            return dict(**result,body_measurement=sim.measured())
        return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('case',choices=['S01','S04','S09'])
    case=parser.parse_args().case
    folder=run('DM-feedback-'+case,model=infer,experiment=Feedback(case),limit=512)
    from evaluate import evaluate
    print(evaluate(folder))
