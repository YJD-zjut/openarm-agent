"""One diagnostic code generation on archived F002 images; no body object."""
from pathlib import Path
from types import SimpleNamespace
import json,sys,time
from hashlib import sha256
from .stream import send, discard
from .runtime import Owner
from r03c import Workspace
from r01_v2_count import count, usage
from r04b_window import room


def run(tag):
    out=Path('runs/r08-jobs')/tag
    out.mkdir()
    source=Path('runs/a72e60fe95e44ab38bdad827691b062a/1.wire')
    w=json.loads(source.read_bytes())
    w.update(messages=[dict(role='system',content='Offline test. Historical observation only; no robot.'),
        dict(role='user',content='Use one workspace call with your own multiline Python program. Set a variable to the TCP position you see in the attached observation. Convert the three coordinates from metres to millimetres, and return them as result. Do not call any tool inside Python.'),
        w['messages'][-1]],tools=[t for t in w['tools'] if t['function']['name']=='workspace'],stream=True)
    w['max_tokens']=room(count(dict(w,max_tokens=4096)))
    n=count(w,output_limit=w['max_tokens'],adaptive=True,engine_window=True)
    def note(kind,**data):
        with (out/'audit.jsonl').open('a') as f:
            print(json.dumps(dict(kind=kind,**data)),file=f)
    state=SimpleNamespace(event=note,readonly=False,unknown=False,diagnostic=None,saved={},
            arm=SimpleNamespace(run=out,wait_seconds=0),log=SimpleNamespace(inflight=False,obs='photo',decide=lambda *a:'offline'),
            deadline=float('inf'),model_tools=w['tools'],current=lambda:dict(id='photo',locked=False),seen=set(),
            source='offline',actor=lambda *a:dict(status='not_started',reason='offline'),feedback=lambda cid,r:r)
    raw=json.dumps(w).encode()
    (out/'1.wire').write_bytes(raw)
    note('input',source=str(source),parent_sha=sha256(source.read_bytes()).hexdigest(),prompt=n,wire=sha256(raw).hexdigest())
    try:
        status,data=send(state,1,raw,float('inf'),timeout=None)
        (out/'1.response').write_bytes(data)
        doc=json.loads(data)
        note('response',status=status,total=usage(n,doc,output_limit=w['max_tokens']),usage=doc['usage'])
        choice,=doc['choices']
        if not choice['message'].get('tool_calls'):
            note('no_program');return
        parsed=Workspace.parse_calls(choice,None,spatial=True)
        if len(parsed)!=1 or parsed[0][1]!='workspace':
            note('no_single_workspace');return
        r=Owner(tag,note).invoke(*parsed[0],lambda *a:Workspace.actor(state,*a),origin='program',snapshot=None)
        note('read_control',result=r)
    finally:
        discard(state)


if __name__=='__main__':run(sys.argv[1])
