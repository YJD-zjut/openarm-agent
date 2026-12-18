"""EXP02-F1 deterministic evidence availability at physical boundaries (not live inference)."""
import json,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from r02_loop import clear
from r03e_duplex import packet,read,Body,timed,pins,prefix
from r03f_motion import Feedback

def candidate(run):
    info=read(run)
    with np.load(run/'tap.npz') as frame:
        observed=packet(frame)
    old=Path('r03c_data/ES08-D2')
    # Historical decision bound to identical observation, not to hidden scene labels.
    from r02_pack import restore
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        restore(old,Path(tmp))
        if observed!=json.loads((Path(tmp)/'1.wire').read_bytes())['messages'][-1]:
            raise RuntimeError('different capture')
    cid,kind,params=json.loads((old/'candidate-1.json').read_bytes())['call']
    if kind!='move' or params.get('frame')!='world':raise ValueError('not absolute')
    return dict(**info,ready_ns=time.monotonic_ns(),parent=cid,args=params)

def compare(s,mode):
    s.source='replay'
    with ThreadPoolExecutor(1) as pool:
        future=pool.submit(candidate,s.arm.run)
        prefix(s)
        start=clear(s)['steps']
        s.event('handoff_boundary',mode=mode,step=start)
        delivered=False
        for i in range(3):
            x=clear(s)
            ready=future.done()
            if ready and not delivered:
                proposal=future.result()
                delivered=True
                s.event('proposal_read',**proposal)
            # Fixed release slots, not a wall-time claim. No writer in reader.
            allow=delivered and i==dict(early=0,late=2,unchanged=None)[mode]
            s.event('opportunity',slot=i,step=x['steps'],ready=ready,admit=allow)
            if allow:
                r=s.actor('next','move',proposal['args'])
                if r['status']!='motion_completed':raise RuntimeError('stopped')
                clear(s)
            if i<2:
                s.source='deterministic'
                r=s.actor('wait'+str(i),'maintain_pose',dict(reference='last_target',steps=12))
                if r['status']!='motion_completed':raise RuntimeError('hold stopped')
                s.source='replay'
        s.event('end_sample',state=clear(s),reader_ready=future.result()['ready_ns'])

if __name__=='__main__':
    mode=sys.argv[1]
    if mode not in ('early','late','unchanged'):raise ValueError(mode)
    pins()
    b=Body(timed('E02','D2'))
    try:
        s=Feedback(b,'plan')
        try:compare(s,mode)
        finally:s.close()
    finally:b.close()
