"""RE-S02. Isolated explicit profile, never a model argument."""
import json
from r01_a11_guard import reserve, EXT

FLAG='--re-boxes-continuous'
CLOCK='--g-clock-continuous'
SENSOR='--r05-sensor-continuous'
DIRECTED='--r05-directed-empty'

from r04b_watchdog import FLAGS
CUES={('--r04-'+c,):c for c in ('same','cue','other',*FLAGS)}

def bind(cfg,boxes,first,fixture,index,d46,profile,loads,clock,damping):
    from r03e_boxes import config
    if not (first and fixture and index==0 and d46 and profile==375 and
            loads is True and (clock is False or (clock is True and boxes=='E02')) and not damping and boxes in ('E02','E05','R04A','R04B','R04C','R04D','R04E','R04F','R04G','R05W','R07W','R08X','R08Y','R08Z')
            and cfg==config(boxes,paced=True)):
        raise ValueError('continuous worker binding')

def command_allowed(cmd,count,continuous):
    if ('drive_steps' in cmd or 'stabilize_release' in cmd or 'release_control' in cmd or 'release_continuity' in cmd or 'continuation' in cmd) and not continuous:raise ValueError('continuous profile only')
    steps=reserve(cmd)  # validate even when there is no cumulative cap
    return continuous or count+steps<=375-(0 if 'maintain' in cmd else EXT)

def receipt(env,continuous):
    inner=env.env
    if bool(inner.ignore_done)!=continuous:
        raise RuntimeError('unexpected environment horizon policy')
    return dict(open_steps=continuous,horizon=inner.horizon,ignore_done=bool(inner.ignore_done),
                control_freq=inner.control_freq,segment_max=54,evaluation_steps=EXT)

def check_worker(arm):
    from rua_r06.signal import PROFILES
    if arm.worker_flags not in ((FLAG,),(CLOCK,),(SENSOR,),(DIRECTED,),*CUES,*PROFILES) or not arm.isolated_r01 or not arm.window46:
        raise ValueError('continuous session binding')
    meta=json.loads((arm.run/'re_window.json').read_bytes())
    if meta.get('ora_level',False) is not ('--r08f-ora-level' in arm.worker_flags):
        raise ValueError('level transfer profile mismatch')
    if meta.get('ora_hold',False) is not ('--r08f-ora-hold' in arm.worker_flags):
        raise ValueError('opening hold mismatch')
    if meta.get('ora_ramp',False) is not ('--r08f-ora-ramp' in arm.worker_flags):
        raise ValueError('jaw ramp mismatch')
    if meta.get('full_lower',False) is not ('--r08f-full-lower' in arm.worker_flags):
        raise ValueError('support matrix profile mismatch')
    if meta.get('ora_descent',False) is not ('--r08f-ora-descent' in arm.worker_flags):
        raise ValueError('descent profile mismatch')
    if meta.get('signal')!=PROFILES.get(arm.worker_flags):
        raise ValueError('signal profile mismatch')
    if meta.get('clock_step')!=(75 if arm.worker_flags not in ((FLAG,),(SENSOR,),(DIRECTED,),*PROFILES) else None):
        raise ValueError('unexpected clock binding')
    if meta.get('directed_empty',False) is not (arm.worker_flags in ((DIRECTED,),*PROFILES)):
        raise ValueError('translation profile mismatch')
    if arm.worker_flags in ((SENSOR,),(DIRECTED,),*PROFILES) and meta.get('sensor_period_steps')!=5:
        raise ValueError('unexpected sensor profile')
    if meta.get('open_steps') is not True or meta.get('ignore_done') is not True:
        raise ValueError('continuous worker receipt')
