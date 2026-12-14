from reference17b import Reference
from natural17b import *
from bridge11 import Arm
class Aligned(Arm):
    scene_inliers17=True
class Fixed(PandaTask):
    sim_class=Aligned
class FixedRef(Reference):
    sim_class=Aligned
if __name__=='__main__':
    root=Path('runs/fix17b')
    root.mkdir()
    order=['C31','B31','D31']
    (root/'version.json').write_text(json.dumps(dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),order=order)))
    for key in order:
        k=key[0]
        assert digest(V/(k+'.npy'))==json.loads(Path('runs/base17b/version.json').read_text())['manifest'][k]['sha']
        text=TASKS[k].split('/')[1].replace('_',' ')+'. Release, withdraw and verify the result.'
        typ=FixedRef if k=='C' else Fixed
        st=time.monotonic()
        try:run(key,experiment=typ(root,key,dict(initial=31,suite12=k),text,None))
        except Exception:
            (root/(key+'.failure')).write_text(traceback.format_exc())
            traceback.print_exc()
        with (root/'cost.jsonl').open('a') as f:
            print(json.dumps(dict(case=key,elapsed=time.monotonic()-st)),file=f)
