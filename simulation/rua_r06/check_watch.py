"""Exercise both modes on identical recorded samples, replacing only inference."""
import json,sys,tempfile
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
from rua_r06.watch import advise
from rua_r05.duplex import MotionWindow
from r04_event import tap


def check(root):
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_text().splitlines()))
    close=next(e for e in events if e['kind']=='dispatch' and e['cmd'].get('grip')==1)
    end=next(e for e in events if e['kind']=='boundary' and e['execution']==close['execution'])
    start=next(e['step'] for e in map(json.loads,(root/'clock.jsonl').read_text().splitlines())
               if e.get('execution')==close['execution'] and e['kind']=='pacing_boundary')
    step=(start//5+2)*5
    src=root/f'r05-frame-{step}.npz'
    observed=tap(src,root.name,received_ns=end["wall_ns"])
    assert close['wall_ns']<observed['capture_ns']<end['wall_ns']
    seen=[]
    goal=next(e['task'] for e in events if e['kind']=='current_user_task')
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)/root.name;folder.mkdir()
        (folder/src.name).symlink_to(src.resolve())
        for mode in ('live','serial'):
            window=MotionWindow()
            window.started_ns=close['wall_ns']
            if mode=='serial':window.finish()
            def request(target,wire,info,*args,**kwargs):
                assert not wire['tools'] and info['source']['evidence']==observed['evidence']
                assert window.is_set()==(mode=='serial')
                seen.append(sha256(json.dumps(wire).encode()).hexdigest())
                (target/'1.response').write_text('{"choices":[{"message":{"content":"fixture"}}]}')
                return dict(call=None,send_ns=0,ready_ns=0,spent=0)
            with patch("rua_r06.stream.read_live",return_value=observed),patch("r04_event.read_live",return_value=observed),patch("rua_r06.watch.request",side_effect=request):
                result=advise(folder,folder,start,goal,'fixture',mode,window)
                assert result['step']==step and result['text']=='fixture'
        assert len(seen)==2 and seen[0]==seen[1]
        return dict(case='offline, mock inference and replayed clock',source=root.name,step=step,
                    frame=observed['evidence'],wire_hashes=seen)

if __name__=='__main__':print(json.dumps(check(Path(sys.argv[1])),indent=2))
