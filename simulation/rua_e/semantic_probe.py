"""Single post-budget proposal with actual tool feedback. Never dispatch."""
import json
import sys
from pathlib import Path
from rua_perception.physical import infer
from backend import put

if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]/'runs/fc6ff9ecef324dc0a7b8c201aec08d83'
    read=lambda f:json.loads((root/f).read_bytes())
    history=read('history.json')
    w=read('11.request.json')
    m=read('11.response.json')['choices'][0]['message']
    assert history[:-2]==w['messages'] and history[-2]==m
    assert history[-1]['tool_call_id']==m['tool_calls'][0]['id']
    assert json.loads(history[-1]['content'])==read('events.json')['calls'][-1]['result']
    w['messages']=history
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=False)
    put(out/'wire.json',w)
    put(out/'response.json',infer(w))
