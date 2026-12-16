from r01_reconcile import *
from copy import deepcopy

def checks(folder):
    h,w,t=load(folder)
    ok=verify(h,w,t)
    tests=[]
    def mutate(label,kind,change):
        x=deepcopy(h)
        change(next(e for e in x if e['kind']==kind))
        tests.append((label,x,w))
    if h[3]['intent']['name']=='move':
        mutate('10mm','authorized',lambda e:e['target']['xyz'].__setitem__(0,e['target']['xyz'][0]+.01))
        mutate('yaw','decision',lambda e:e['intent']['args'].update(yaw_world_rad=0.42))
    mutate('command','dispatch',lambda e:e.update(cmd={}))
    mutate('receipt','receipt',lambda e:e.update(call_id='alien'))
    mutate('status','receipt',lambda e:e['result'].update(status='unknown'))
    mutate('ex','receipt',lambda e:e['result'].update(execution='wrong'))
    mutate('rev','receipt',lambda e:e['result'].update(revision='bad'))
    tests.append(('drop_ack',h[:12]+h[13:],w))
    tests.append(('late',h+[h[12]],w))
    tests.append(('duplicate',h[:13]+h[12:],w))
    tests.append(('swap',h[:6]+[h[7],h[6]]+h[8:],w))
    if w[0]['revision']==REV:
        for reason in ('scan','clock','tail','worker_cmd'):
            x=deepcopy(w)
            if reason=='scan': x[1]['samples'][1]=x[1]['samples'][0]
            if reason=='clock': x[1]['samples'][1][2]+=.001
            if reason=='tail': x[1]['samples'].pop()
            if reason=='worker_cmd': x[1]['cmd']={}
            tests.append((reason,h,x))
    for name,x,y in tests:
        try:verify(x,y,t)
        except (ValueError,KeyError,StopIteration):continue
        raise AssertionError(name)
    print(folder,ok,len(tests),'mutations rejected')

if __name__=='__main__':
    import sys
    for folder in sys.argv[1:]:checks(Path(folder))
