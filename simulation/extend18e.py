"""Secondary budget diagnostic. No cloud, no route edits."""
from loop18e import *
class Extra(Table):
    def setup(self):
        cfg,api,text,_=super().setup()
        return cfg,api,text,19
class More(Replay):
    def __call__(self,d):
        if self.i==14:return local(d)
        return super().__call__(d)
if __name__=='__main__':
    p=R/read(R/'Q18e/D2/run.json')['run']
    root=R/'X18e';root.mkdir()
    task=Extra(root,'D2',dict(initial=0,fixture14=1802),read(p/'0.request.json')['messages'][1]['content'],None)
    (task.slot/'source.json').write_text(json.dumps(dict(run=p.name,forced=14,step=99)))
    run('D2',model=More(p,13),experiment=task)
