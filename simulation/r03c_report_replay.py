"""Offline C22 last-turn continuation, no physical capability."""
from pathlib import Path
import json,time,tempfile
from types import SimpleNamespace as NS
from r02_pack import restore
from r03c_terminal import Reporter,scoped
from r03c_closeout import build
from r03c import Workspace
def replay():
    p=Path('r03c_data/C22')
    result=json.loads(build(p)['messages'][-1]['content'])
    result['receipt']=scoped(result['receipt'])
    events=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    spent=[e['spent'] for e in events if e['kind']=='charge'][-1]
    with tempfile.TemporaryDirectory() as tmp:
        restore(p,Path(tmp))
        w=json.loads((Path(tmp)/'20.wire').read_bytes())
    m=json.loads((p/'20.response').read_bytes())['choices'][0]['message']
    ms=w['messages']+[m,dict(role='tool',tool_call_id=m['tool_calls'][0]['id'],content=json.dumps(result))]
    dest=Path('r03c_report_replay')
    dest.mkdir()
    def event(kind,**kw):
        with (dest/'audit.jsonl').open('a') as f:print(json.dumps(dict(kind=kind,**kw)),file=f)
    s=NS(unknown=False,log=NS(inflight=False),arm=NS(run=dest),event=event,trial_tokens=320000,
         delivery=lambda x,y:event('delivery',accepted=bool(y.get('choices'))),
         prepare_context=lambda p,n:p,text_call=lambda t:Workspace.text_call(None,t))
    start=time.monotonic()
    print(Reporter.closeout(s,ms,spent,start+75)[:180])
    event('elapsed',seconds=time.monotonic()-start)
if __name__=='__main__':replay()
