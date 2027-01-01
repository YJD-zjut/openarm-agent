"""Optical counterfactual for the existing separated OpenArm tabletop.

The model may choose any action, observation or stopping strategy. All scene
changes use the existing simulation-clock fixture, never object motion.
"""
from rua_r08m.foundation.indicator import CASES, SignalSetup, SignalMaterial


TASK=(
    'Move the initially yellow rectangular box to a different empty spot on the table. '
    'Choose a spot with smaller Base Y than the starting center of this box. '
    'The initially blue cube is a signal lamp. If that cube ever appears red '
    'while you work, choose a spot with larger Base Y than the starting center '
    'of the box instead. Leave the other object untouched. Leave the box resting '
    'on the table, release it, withdraw your hand and report what you observed '
    'and achieved, including any uncertainty.'
)
PROFILES={'delivery-'+k:k for k in CASES}


def experiment(base,fixture):
    class Material(SignalMaterial,base.sim_class):
        pass
    class Delivery(SignalSetup,base):
        sim_class=Material
    a=Delivery(task=TASK,semantic_port=0)
    a.case=PROFILES[fixture]
    return a
