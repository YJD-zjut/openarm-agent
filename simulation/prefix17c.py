"""Force only D31 historic first six calls with current opaque handles.
A1 continues at 7th call (first placement decision), P uses same placement target.
"""
from trial17c import *
from agent import local
import json
old=Path('runs/45591f5d5a534ffc83951a94389b9c5b')
def read(p):return json.loads(p.read_text())
class Replay:
    def __init__(self,n):self.n=n;self.i=0
    def __call__(self,d):
        i=self.i
        self.i+=1
        if i>=self.n:return local(d)
        out=read(old/f'{i}.response.json')
        out.pop('usage',None)
        out['origin']='historical_action_reexecuted'
        f=out['choices'][0]['message']['tool_calls'][0]['function']
        a=json.loads(f['arguments'])
        rows=[json.loads(m['content']) for m in d['messages'] if m['role']=='tool']
        if i in (1,5):a['snapshot_id']=rows[-1]['snapshot_id']
        if i==2:a['object_id']=rows[-1]['id']
        if i==3:a['preview_id']=rows[-1]['options'][1]['preview_id']
        if i==6:a.update(snapshot_id=rows[4]['snapshot_id'],target_id=rows[5]['id'])
        f['arguments']=json.dumps(a)
        return out
if __name__=='__main__':
    for mode,typ,n in [('matchedP',Planned,7),('matchedA1',ViaTask,6)]:
        root=Path('runs/'+mode+'17c')
        root.mkdir()
        (root/'version.json').write_text(json.dumps(dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),forced=n)))
        run('D31',model=Replay(n),experiment=typ(root,'D31',dict(initial=31,suite12='D'),read(old/'0.request.json')['messages'][1]['content'],None))
