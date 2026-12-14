from natural17b import *
from fix17b import Fixed
from route17c import ViaTask,Planned
if __name__=='__main__':
    order=[('A18c',i) for i in (1,0,2)]
    for mode in ['A18c']:
        root=Path('runs/'+mode)
        root.mkdir()
        (root/'version.json').write_text(json.dumps(dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),order=order)))
    assert digest(V/'D.npy')==json.loads(Path('runs/base17b/version.json').read_text())['manifest']['D']['sha']
    for mode,i in order:
        root=Path('runs/'+mode)
        key='D'+str(i)
        text=TASKS['D'].split('/')[1].replace('_',' ')+'. Release, withdraw and verify the result.'
        typ=Planned
        st=time.monotonic()
        try:run(key,experiment=typ(root,key,dict(initial=0,fixture14=1800+i),text,None))
        except Exception:
            (root/(key+'.failure')).write_text(traceback.format_exc())
            traceback.print_exc()
        with (root/'cost.jsonl').open('a') as f:
            print(json.dumps(dict(case=key,elapsed=time.monotonic()-st)),file=f)
