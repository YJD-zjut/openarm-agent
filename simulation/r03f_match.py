"""Replay the same measured processing duration and proposal after validating both views."""
import hashlib,json,time,sys
from r03f_loaded import pins,load,Loaded,config,Feedback,trial
from r03f_evidence import root

def matched(run,wire,info,turn,spent):
    old=json.loads((root/'FS13/candidate-1.json').read_bytes())
    digest=hashlib.sha256(json.dumps(wire).encode()).hexdigest()
    if digest!=old['wire'] or old['call'][1:]!=['observe',{}]:raise ValueError('source changed')
    delay=old['ready_ns']-old['received']
    due=info['received']+delay
    time.sleep(max(0,(due-time.monotonic_ns())/1e9))
    info.update(call=old['call'],source='FS13',wire=digest,due_ns=due,ready_ns=time.monotonic_ns())
    (run/'matched.json').write_text(json.dumps(info))
    return info

if __name__=='__main__':
    mode=sys.argv[1]
    if mode not in ('serial','async'):raise ValueError(mode)
    pins()
    load('ES10')
    b=Loaded(config('E02'))
    try:
        s=Feedback(b,'plan')
        try:trial(s,mode,reader=matched,source='replay')
        finally:s.close()
    finally:b.close()
