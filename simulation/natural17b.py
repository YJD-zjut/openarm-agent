from suite12 import *
from trial11 import PandaTask,run
def main():
    root=Path("runs/base17b")
    root.mkdir()
    freeze=json.loads(Path("runs/engine13/freeze.json").read_text())
    order=['B31','C31','A31','D31']
    (root/'version.json').write_text(json.dumps(dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),order=order,manifest=freeze['manifest'])))
    for key in order:
        k=key[0]
        assert digest(V/(k+'.npy'))==freeze['manifest'][k]['sha']
        text=TASKS[k].split('/')[1].replace('_',' ')+'. Release, withdraw and verify the result.'
        st=time.monotonic()
        try:
            run(key,experiment=PandaTask(root,key,dict(initial=int(key[1:]),suite12=k),text,None))
        except Exception:
            (root/(key+'.failure')).write_text(traceback.format_exc())
            traceback.print_exc()
        with (root/'cost.jsonl').open('a') as f:
            print(json.dumps(dict(case=key,elapsed=time.monotonic()-st)),file=f)
if __name__=='__main__':main()
