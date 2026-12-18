"""Serial, independent OpenArm simulation. No evaluator imported."""
import sys
from rua_e.linked import Linked
from rua_e.episode import Scene,run,infer
from rua_e.explicit import position
from rua_f.exit_path import CartesianExit
from rua_f.sensor import Observer


class Instrumented(CartesianExit,Observer,Scene):
    pass


class Policy(Linked):
    sim_class=Instrumented
    system=Linked.system+' 当前测量来自仿真，指接触不表明承重。是否调用专业能力由你选择。'

    def call(self,s,n,a,ev):
        result=super().call(s,n,a,ev)
        if 'tcp_pose' in result:
            result['tcp_position_base_m']=position(result['tcp_pose'])
        return result


if __name__=='__main__':
    tag,case,goal=sys.argv[1:]
    print(run(tag,model=infer,experiment=Policy(case,goal),limit=512))
