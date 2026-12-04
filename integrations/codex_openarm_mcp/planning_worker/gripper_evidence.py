"""Read only the sealed opening feedback; never substitute a command for feedback."""
from decimal import Decimal
import hashlib
import re


def opening_feedback(base, received_unix_ns):
    path=base/'after_agent_open/gripper_open.log'
    text=path.read_text()
    rows=re.findall(r'\[INFO\] \[([0-9]+\.[0-9]+)\].*step result: position=([0-9.]+),.*stalled=(True|False), reached_goal=(True|False)',text)
    if not rows or '"state": "opening_sequence_finished"' not in text:
        raise ValueError('historical_opening_feedback_missing')
    stamp,position,stalled,reached=rows[-1]
    stamp_ns=int(Decimal(stamp)*1_000_000_000)
    if type(received_unix_ns) is not int or received_unix_ns < stamp_ns:
        raise ValueError('opening_feedback_after_observation')
    if stalled!='False' or reached!='True':raise ValueError('historical_opening_not_completed')
    return {'position_m':float(position),'source':'sealed_gripper_action_result_log',
        'source_file':'after_agent_open/gripper_open.log','sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'stamp_ns':stamp_ns,'observation_delay_seconds':(received_unix_ns-stamp_ns)/1e9,
        'same_frame_measured':False,'rounded_log_value':True,
        'meaning':'Last reported joint slide after opening, not current feedback, inner jaw gap or verified force.'}
