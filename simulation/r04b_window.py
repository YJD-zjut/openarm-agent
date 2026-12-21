"""Isolated Qwen4 live.json. Keep history policy independent of output expansion."""
from r03f_continue import GLOSS
from r03g2 import WINDOW

# Basalt 0.7.3 serve/prompt.py CTX_SLACK and service.py _fit.
SLACK=8
def room(n):
    if type(n) is not int or not 0<n<WINDOW-SLACK:
        raise ValueError('no output space after engine reserve')
    return WINDOW-SLACK-n

def define(w):
    h,*ms=w['messages']
    if h['role']!='system' or GLOSS in h['content']:raise ValueError('unexpected header')
    note=GLOSS+' gap_m is the range of the two finger joint positions in m. empty=true means no tracked contact body; supported=false with no tracked body does not describe any object. A surface point is scoped to its source pixel and capture time.'
    return dict(w,messages=[dict(h,content=h['content']+note),*ms])
