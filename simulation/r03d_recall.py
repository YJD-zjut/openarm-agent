"""D31 explicitly prompted retrieval. Local observations only, no outcome oracle."""
from r03d_compare import Compare,Body,pins,trial
from r03c import tool
from r03d_live_preview import TASK
from pathlib import Path
import json,hashlib

def examples():
    root=Path('r03c_data')
    records=[]
    for tag in ('D29','D30-z','D30-xy','D30-both'):
        path=root/tag
        hashes=json.loads((path/'files.json').read_bytes())
        log,=path.glob('?'*32+'.jsonl')
        raw=log.read_bytes()
        assert hashlib.sha256(raw).hexdigest()==hashes[log.name]
        events=list(map(json.loads,raw.splitlines()))
        dispatch={e['execution']:e['cmd'] for e in events if e['kind']=='dispatch'}
        effects=[]
        for e in events:
            r=e.get('result',{})
            if e['kind']!='receipt' or not r.get('execution'):continue
            cmd=dispatch[r['execution']]
            body=r.get('body') or {}
            if not ('grip' in cmd or 'hold_steps' in cmd):continue
            effects.append(dict(measurement='retention' if 'hold_steps' in cmd else 'jaw contact',
                status=r['status'],contacts=body.get('contact_checks'),reason=r.get('reason')))
        records.append(dict(id=log.stem,source='autonomous' if tag=='D29' else 'developer intervention',effects=effects))
    return records

class Recall(Compare):
    def parse_calls(self,choice,snapshot,*,spatial):
        from r03c import protocol
        calls=choice['message'].get('tool_calls') or []
        if not self.diagnostic and len(calls)>1 and any(
                c.get('function',{}).get('name')=='past_contact_records' for c in calls):
            self.read_ids=set()
            return protocol(choice,snapshot,spatial=spatial,additional_reads=('past_contact_records',))
        return super().parse_calls(choice,snapshot,spatial=spatial)

    @property
    def model_tools(self):
        tools=super().model_tools
        if not self.diagnostic:
            tools.append(tool('past_contact_records','Read earlier open-hand approach and jaw contact outcomes, with provenance and limits. No reference poses.',{},[]))
        return tools
    def actor(self,cid,name,a):
        if name!='past_contact_records' or self.diagnostic:return super().actor(cid,name,a)
        if not cid or cid in self.seen or self.log.inflight or self.unknown:raise RuntimeError('invalid read')
        self.seen.add(cid)
        self.log.decide(self.log.obs,self.source,dict(name=name,call_id=cid,args=a,state_id=self.current()['id']))
        if a:return self.feedback(cid,dict(status='not_started',reason='unexpected arguments'))
        return self.feedback(cid,dict(status='read',historical=True,records=examples(),
            scope='One previous Panda initial state, same control profile. First approach previews all showed zero visible palm and finger overlap, with some samples between pads. Visible samples do not establish contact quality. No identity, lift, or transfer guarantee. Unknown execution must not be replayed.'))

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_anchor'))
    try:
        s=Recall(b,'conditional')
        try:trial(s,TASK+' Consult past_contact_records and assess whether those records apply here. Choose your own actions.',s.deadline)
        finally:s.close()
    finally:b.close()
