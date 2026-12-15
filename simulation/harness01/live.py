"""One episode, one actuator writer. Policy and Panda controller unchanged."""
from .ledger import Episode
from .perception import Evidence,digest
from hashlib import sha256
from time import monotonic_ns


def attach(task,source='self'):
    started,call=task.started,task.call
    def start(s):
        started(s)
        led=Episode(s.run,body='Panda',policy='qwen4',capability='HA',episode=s.run.name)
        s.scene=Evidence(s.scene,led)
        s.scene.snapshot=None
        close=s.close
        def end():
            try:close()
            finally:led.file.close()
        s.close=end

    def dispatch(s,n,a,e):
        led=s.scene.ledger
        i=len(e['requests'])-1
        request=s.run/f'{i}.request.json'
        link=led.emit('proposal',source=source,turn=i,tool=n,args=a,
                      request=sha256(request.read_bytes()).hexdigest(),at=monotonic_ns())
        move=n in ('place_on_support','execute_grasp_attempt')
        if move:
            if not s.snap or s.snap!=s.scene.snapshot or s.locked:
                raise ValueError('no active observation')
            decision=led.decide(led.obs,source,dict(proposal=link,tool=n,args=a))
            action=led.begin(decision,a['after_operation'])
        before=s.ops
        try:
            z=call(s,n,a,e)
        except Exception as err:
            if move:
                unknown=s.ops!=before
                if unknown:s.locked=True
                led.finish(action,dict(status='unknown' if unknown else 'not_started',
                                       operation_number=s.ops,reason=str(err)))
            led.emit('failure',proposal=link,error=str(err),at=monotonic_ns())
            raise
        if move:
            led.finish(action,z)
        led.emit('receipt',proposal=link,at=monotonic_ns(),result=z)
        if s.snap!=s.scene.snapshot:
            s.scene.snapshot=s.snap
            if s.snap:
                data=s.data
                cams={c:dict(rgb=digest(data[c]),depth=digest(data[c+'_z']),
                             intrinsics=data[c+'_K'].tolist(),transform=data[c+'_T'].tolist(),
                             display=sha256((s.run/(s.snap+c+'.png')).read_bytes()).hexdigest())
                      for c in task.cameras}
                led.observe(s.snap,cams,s.state()['steps'])
                led.emit('sample',sim_time=float(data['time']),receipt_ns=monotonic_ns(),
                         png='bridge11-ticks',colors='RGB')
        return z
    task.started=start
    task.call=dispatch
