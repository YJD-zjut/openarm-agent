from natural17b import *
from fix17b import Fixed
from route17c import ViaTask,Planned
if __name__=='__main__':
    order=[('P',31),('A1',31),('A1',23),('A0',23),('P',23)]
    for mode in ['A0','A1','P']:
        root=Path('runs/'+mode+'17c')
        root.mkdir()
        (root/'version.json').write_text(json.dumps(dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),order=order)))
    assert digest(V/'D.npy')==json.loads(Path('runs/base17b/version.json').read_text())['manifest']['D']['sha']
    for mode,i in order:
        root=Path('runs/'+mode+'17c')
        key='D'+str(i)
        text=TASKS['D'].split('/')[1].replace('_',' ')+'. Release, withdraw and verify the result.'
        typ=dict(A0=Fixed,A1=ViaTask,P=Planned)[mode]
        st=time.monotonic()
        try:run(key,experiment=typ(root,key,dict(initial=i,suite12='D'),text,None))
        except Exception:
            (root/(key+'.failure')).write_text(traceback.format_exc())
            traceback.print_exc()
        with (root/'cost.jsonl').open('a') as f:
            print(json.dumps(dict(case=key,elapsed=time.monotonic()-st)),file=f)
