"""Explicit alternative for the Monitor isolated continuation launcher only."""
from contextlib import contextmanager
import os
from pathlib import Path
from .clip_local_service import Resident
from .continuation import UserInstruction
from .semantic_watch import SemanticWatch
from .two_world import SeparatedWorld


class WatchSingle(UserInstruction,SemanticWatch):
    pass


class WatchPair(UserInstruction,SemanticWatch,SeparatedWorld):
    pass


@contextmanager
def resident_policy(layout,tag,task,semantic_port,port,**extras):
    policy={'single':WatchSingle,'pair':WatchPair}[layout]
    if extras:
        from .motion_review import MotionReview
        class Reviewed(MotionReview,policy):
            pass
        policy=Reviewed
    out=Path(os.environ['R04_OUTPUT'])
    with Resident(out/'professional-service',tag,'cpu',port=port) as client:
        with policy(task=task,semantic_port=semantic_port,predictor=client.predict,**extras) as instance:
            yield instance
