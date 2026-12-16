from r01_reconcile import load,verify,digest,Path
import sys
for path in sys.argv[1:]:
    for variant in ('same','negated','scaled','rotate','frame','one_side','stale_hash'):
        h,w,t=load(Path(path))
        if 'xyz' not in h[5]['target']:continue
        if variant=='stale_hash' and w[0]['revision']!='panda-bound-2':continue  # no such field in v1
        a=h[5]['target']
        q=a['quat']
        if variant=='frame':a['frame']='current_tcp'
        elif variant=='rotate':q[:2]=[-q[1],q[0]]
        elif variant=='scaled':q[:]=[2*x for x in q]
        elif variant!='same':q[:]=[-x for x in q]
        if variant!='one_side':
            h[7]['cmd']['quat']=q
            if w[0]['revision']=='panda-bound-2':
                w[1]['cmd']['quat']=q
                if variant!='stale_hash':
                    h[8]['proof'].update(command_hash=digest(h[7]['cmd']),audit_hash=digest(w[1]))
        try:verify(h,w,t)
        except ValueError:passed=False
        else:passed=True
        assert passed==(variant in ('same','negated')),(variant,path)
        print(Path(path).name,variant,passed)
