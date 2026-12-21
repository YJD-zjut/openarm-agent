"""New isolated paired runs. Reuse exact free driver including its original model and guard."""
import sys
from r04a_pair import PAIRS,SIGNALS
from r04b_session import Session,OriginalTerms
from r03g_open import run

CASES={'R04S201':('cue',Session),'R04S202':('same',OriginalTerms),
       'R04S203':('same',Session),'R04S204':('cue',OriginalTerms)}

def register(tag):
    condition,policy=CASES[tag]
    if tag in PAIRS or tag in SIGNALS:raise ValueError('already registered')
    PAIRS[tag]=('E02','blue cube',policy)
    SIGNALS[tag]=condition

if __name__=='__main__':
    tag,=sys.argv[1:]
    register(tag)
    run(tag)
