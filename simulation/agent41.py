from branch38 import Joined,task,Cards,attach,run,sys
import cases41
k=sys.argv[1]
assert k in [s+str(i) for s in 'KB' for i in range(41,45)]
t=task('YA',k)
t.sim_class=Joined
c=Cards(t,'CP')
attach(t,'self')
run(k,experiment=t,model=c.model)
