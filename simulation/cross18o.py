"""Internal goal swaps on two archived LIBERO worlds. No object state reaches the actor."""
from collect18m import *
import shutil
O=Path('../../v18o')
R=Path('runs')
targets={'P':'chocolate_pudding','B':'bbq_sauce'}
layouts={'1':(1842,'P',18),'2':(1851,'B',26)}
order=['B1','P2','P1','B2']
for j,k in enumerate(order):
 cases[k]=1861+j,'libero_object/pick_up_the_'+targets[k[0]]+'_and_place_it_in_the_basket',layouts[k[1]][2]
def create(k):
 n,old,_=layouts[k[1]];p=R/'cross14'/str(n);out=directory(k);out.mkdir()
 for f in ('states.npy','cameras.json'):shutil.copyfile(p/f,out/f)
 t=(p/'task.bddl').read_text()
 world,goal=t.split('(:goal')
 new=targets[k[0]]
 world=world.replace('Pick the '+targets[old].replace('_',' ')+' and','Pick the '+new.replace('_',' ')+' and')
 goal=goal.replace(targets[old]+'_1',new+'_1')
 assert new+'_1 basket_1_contain_region' in goal
 (out/'task.bddl').write_text(world+'(:goal'+goal)
 (out/'source.json').write_text(json.dumps(dict(source=n,goal=new,internal=True)))
if __name__=='__main__':
 for k in sys.argv[1:] or order:
  create(k)
  run(k,experiment=task('OA',k))
