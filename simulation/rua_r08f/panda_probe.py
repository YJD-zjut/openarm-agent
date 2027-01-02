"""F252. Offline wire transport test. Deliberately no robot or model."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from .panda_cell import Notebook,interface
from .runtime import invoke
from .stream import receive,discard


class Base:
    def __init__(self,methods):
        self.arm=SimpleNamespace(run=Path('no_body'),wait_seconds=0)
        self.log=SimpleNamespace(obs='old',inflight=False,decide=lambda *a:'probe')
        self.snapshot={'snapshot_id':'old','state_id':'old'}
        self.diagnostic=None
        self.unknown=self.readonly=False
        self.deadline=float('inf')
        self.seen=set()
        self.source='offline'
        self.active_task_event='original'
        self.notes=[]
        self.saved={}
        self.model_tools=methods
        self.echo_value=True
        self.notebook_offered=True
        self.methods={x['function']['name'] for x in methods if x['function']['name']!='workspace'}
        self.enter=Event()

    def actor(self,cid,name,args):
        self.enter.set()
        return dict(status='not_started',reason='offline no actuator')

    def event(self,kind,**kv):
        self.notes.append(dict(kind=kind,**kv))

    def feedback(self,cid,value):
        from r04_workspace import composition_feedback
        return composition_feedback(value)

    def current(self):
        return dict(id='old',locked=False)


class Fixture(Notebook,Base):
    live_statements=True

    def select(self,key):
        return [v for v in self.notes if v['kind']==key]

    def submit(self,turn,stream):
        archive=BytesIO()
        try:
            raw=receive(self,turn,stream,archive)
            choice=json.loads(raw)['choices'][0]
            call,=self.parse_calls(choice,self.snapshot,spatial=True)
            result=invoke(self,*call)
            return result,raw,archive.getvalue()
        finally:
            discard(self)


def probe():
    root=Path(__file__).parent/'F063'
    manifest={p:h for h,p in (v.split('  ',1) for v in
                  (root/'originals.sha256').read_text().splitlines())}
    old=json.loads((root/'cells.json').read_bytes())
    results=[]
    for record in old['cells']:
        turn=record['turn']
        def read(ext):
            path=f"{old['run']}/{turn}.{ext}"
            raw=(Path('runs')/path).read_bytes()
            assert sha256(raw).hexdigest()==manifest[path]
            return raw
        wire=json.loads(read('wire'))
        projected,methods=interface(wire)
        assert len(methods)==len(wire['tools'])-1 and len(projected['tools'])==1
        response=read('response')
        saved=read('sse')
        probe=Fixture(wire['tools'])
        def gated():
            held=False
            for row in saved.splitlines(keepends=True):
                yield row
                if not held and row.startswith(b'data: {'):
                    item=json.loads(row[5:])
                    for tc in item['choices'][0]['delta'].get('tool_calls',[]):
                        if '\\n' in tc['function'].get('arguments',''):
                            held=True
                            if not probe.enter.wait(5):
                                raise RuntimeError('no dispatch before suffix')
        result,data,copied=probe.submit(turn,gated())
        assert json.loads(data)==json.loads(response) and copied==saved
        commit,ret=probe.select('runtime_call')
        rpc,=probe.select('notebook_rpc')
        assert (rpc['live'] and commit['cid']==ret['cid']==rpc['child'] and
                rpc['parent']==record['outer'] and ret['receipt']=='not_started' and
                result['status']=='not_started' and not probe.saved and not probe.prefix)
        original=record['children'][0]
        assert original['tool']==rpc['tool']
        results.append(dict(turn=turn,tool=rpc['tool'],parent=rpc['parent'],frame=rpc['live']['frame'],
             method_count=len(methods),raw_sha256=sha256(saved).hexdigest(),status=result['status'],
             statement=rpc['live']['statement_sha'],identical_collection=True))
    return dict(run=old['run'],scope='delayed suffix, original bytes, simulated refusal; no timing or physics claim',
                samples=results)


if __name__=='__main__':
    print(json.dumps(probe(),indent=2,allow_nan=False))
