"""Optical counterfactual for the existing separated OpenArm tabletop.

The model may choose any action, observation or stopping strategy. All scene
changes use the existing simulation-clock fixture, never object motion.
"""
from rua_r08m.foundation.indicator import CASES, SignalSetup, SignalMaterial, WINDOW


TASK=(
    'Move the initially yellow rectangular box to a different empty spot on the table. '
    'Choose a spot with smaller Base Y than the starting center of this box. '
    'The initially blue cube is a signal lamp. If that cube ever appears red '
    'while you work, choose a spot with larger Base Y than the starting center '
    'of the box instead. Leave the other object untouched. Leave the box resting '
    'on the table, release it, withdraw your hand and report what you observed '
    'and achieved, including any uncertainty.'
)
# Isolate temporal evidence use from having to solve a signed target
# displacement. No cue, case, motion schedule or body configuration is sent.
CUSTODY=(
    'Pick up the initially yellow rectangular box and lift it clear of the table. '
    'The initially blue cube is a signal lamp. If that cube ever appears red '
    'while you work, finish with the box held off the table. Otherwise put the '
    'box down on a clear part of the table, release it and withdraw your hand. '
    'Leave the other object untouched. Report what you observed and actually '
    'achieved, including any uncertainty.'
)
CURRENT=CUSTODY.replace('ever appears red while you work',
                        'appears red in the latest snapshot after the lift')
# Same clock and duration as the early treatment, shifted by five s.
# Like WINDOW, this is an experimental fixture only. Never a control timeout.
LATER=tuple(t+5 for t in WINDOW)
QUESTIONS={'delivery':TASK,'custody':CUSTODY,'later':CUSTODY,'latest':CURRENT}
PROFILES={prefix+'-'+k:k for prefix in QUESTIONS for k in CASES}


def window(fixture):
    if fixture not in PROFILES:
        raise KeyError(fixture)
    return LATER if fixture.startswith(('later-','latest-')) else WINDOW


def question(fixture):
    if fixture not in PROFILES:
        raise KeyError(fixture)
    return QUESTIONS[fixture.split('-',1)[0]]


def experiment(base,fixture):
    class Material(SignalMaterial,base.sim_class):
        pass
    class Delivery(SignalSetup,base):
        sim_class=Material
        signal_window=window(fixture)
    a=Delivery(task=question(fixture),semantic_port=0)
    a.case=PROFILES[fixture]
    return a
