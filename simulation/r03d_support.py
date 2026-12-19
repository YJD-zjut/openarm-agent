"""D16 isolated table-touch candidate. No release authority or task inference."""
import numpy as np

def validate_config(cfg):
    if cfg not in [dict(fixture14=4102,initial=0,r02_hand=True,r03=True,
                 r03d_close='measured',r03d_support=m) for m in ('table','table_anchor','table_paced')]:
        raise ValueError('unsupported contact profile')

def validate(cmd,state,facts,g):
    if 'motion_criteria' in cmd:
        from r02_motion_criteria import criteria
        criteria(cmd['motion_criteria'])
        cmd={k:v for k,v in cmd.items() if k!='motion_criteria'}
    if (set(cmd)!={'xyz','quat','until_support'} or cmd['until_support'] is not True or
        g!=1 or facts['empty'] or not facts['opposed_recent'] or facts['supported'] or
        not cmd['xyz'][2]<state['eef'][2]):
        raise ValueError('requires descending held motion from air')

def tabletop(x,body):
    # Existing audit model identifies table geom 6 on floor body 1.
    contacts=[p for p in x['pairs'] if set(p[2:4])=={1,body}]
    if not contacts or len(contacts)!=len(x['objects'][body]['links']):return False
    for p in contacts:
        i=p[2:4].index(1)
        normal=np.asarray(p[6],float)*(1 if i==0 else -1)
        if p[i]!=6 or p[7]<0 or not np.allclose(normal,[0,0,1],atol=1e-8,rtol=0):
            return False
    return True

def pace(u):
    """D35 diagnostic only. Preserve direction and reduce peak OSC translation."""
    return u * (.24 / max(.24, float(np.max(np.abs(u)))))
