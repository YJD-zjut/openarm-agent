"""Developer-only paired comparison on unchanged, known fixtures."""
import sys
from rua_r08m.bench import condition
from rua_r08m.west_control import fixture
from rua_r08m.paired_world import Base
from .plane import Plane


def compare(body,layout):
    if layout=='west':
        class Policy(Base):
            sim_class=body
        return fixture(Policy(task='developer diagnostic only',semantic_port=0),
                       [.28,-.20],[.37,-.08])
    if layout=='shift':
        return condition(layout,body)
    raise ValueError('unregistered comparison')


if __name__=='__main__':
    print(compare(Plane,sys.argv[1]),flush=True)
