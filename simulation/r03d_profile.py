"""Offline receipt/effect join for Panda. Never fabricates a measurement."""
import math
from rua_perception.body_profile import panda_receipt

def join(receipt,effect):
    key=receipt.get('execution')
    if (not key or effect.get('kind')!='effect' or effect.get('execution')!=key or
            receipt.get('status') not in ('motion_completed','partial','interrupted')):
        raise ValueError('unconfirmed execution')
    original=effect['result']
    required=('execution','revision','status','steps','operation_number','stage')
    if any(k not in original or receipt.get(k)!=original[k] for k in required):
        raise ValueError('effect mismatch')
    b=receipt['body']
    t=effect['sim_time']
    if (not math.isfinite(t) or b['time']!=t or b['steps']!=receipt['steps'] or
            original.get('measured_time',t)!=t or receipt.get('measured_time',t)!=t):
        raise ValueError('clock mismatch')
    data=panda_receipt(dict(receipt,measured_time=t))
    return dict(data,time_basis='matched effect.sim_time and body.time',
                native_time='measured_time' in receipt)
