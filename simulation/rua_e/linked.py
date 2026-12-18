"""Bind the agent-selected alternative before any call to the existing preview."""
import json
import sys
from pathlib import Path
from backend import put
from rua_e.episode import Trial,infer,run
from rua_e.reference import References,schema


class Linked(Trial):
    def setup(self):
        cfg,api,prompt,budget=super().setup()
        self.refs=References()
        return cfg,[schema(t) for t in api],prompt,budget

    def call(self,s,n,a,ev):
        if n=='prepare_grasp_preview':
            a=self.refs.resolve(a,s.snap,getattr(s,'views',{}))
        r=super().call(s,n,a,ev)
        if n=='segment':
            return dict(measured_patches=self.refs.offer(r,s.views[a['camera']]),**r)
        return r


def replay(archive,dest):
    read=lambda p:json.loads(p.read_bytes())
    src=archive/'runs/fc6ff9ecef324dc0a7b8c201aec08d83'
    w=read(archive/'EM-X02/wire.json')
    m=w['messages'][-1]
    report=json.loads(m['content'])
    assert report==read(src/'segment-11/report.json')
    sid=report['source']['snapshot_id']
    views=read(src/(sid+'.surfaces.json'))
    refs=References()
    patches=refs.offer(report,views[report['source']['camera']])
    m['content']=json.dumps(dict(measured_patches=patches,**report),ensure_ascii=False)
    w['tools']=[schema(t) for t in w['tools']]
    dest.mkdir(exist_ok=False)
    put(dest/'wire.json',w)
    r=infer(w)
    put(dest/'response.json',r)
    for c in r.get('choices',[]):
        for call in c['message'].get('tool_calls',[]):
            if call['function']['name']=='prepare_grasp_preview':
                print(refs.resolve(json.loads(call['function']['arguments']),sid,views))


if __name__=='__main__':
    if sys.argv[1]=='X04':
        replay(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        raise ValueError('unknown probe')
