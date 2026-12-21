"""R04-05 physical route check, no model input."""
import sys
from r04_route import Route
from r04_wrist import GOAL,AXES
from r03g_probe import control


def run(s,tag):
    s.source='deterministic'
    a=dict(frame='world',xyz_m=GOAL,orientation=AXES)
    if s.actor('vision','observe',{})['status']!='read':raise RuntimeError('no observation')
    p=s.actor('plan','preview_move',a)
    if p['status']!='read':raise RuntimeError('no preview')
    r=s.actor('follow','follow_plan',dict(ref=p['ref'],route='rotation'))
    print(tag,r['status'],r.get('reason'),s.current()['steps'],s.current()['eef'])
    if not (s.unknown or s.current()['locked']) and s.current()['steps']>10:
        stale=s.actor('old','follow_plan',dict(ref=p['ref'],route='rotation'))
        print('old',stale['status'],s.current()['steps'])
        if stale['status']!='not_started':raise RuntimeError('inspect stale response')


if __name__=='__main__':
    tag=sys.argv[1]
    if tag not in ('R04S41','R04S42'):raise ValueError('trial')
    control(tag,run,Route,scene='R04A')
