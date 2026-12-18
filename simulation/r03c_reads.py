"""C26 read-only program batches. No host interpretation of generated code."""
from r03c_terminal import Reporter
from r03c import protocol
from r03b_batch import parse
READS=frozenset(('surface_point','hand_relation','hand_geometry','read_body_state'))
def mixed(choice,snapshot,*,spatial):
    calls=choice['message'].get('tool_calls') or []
    try:
        names=[c['function']['name'] for c in calls]
        if len(calls)>1 and 'workspace' in names and all(n in READS or n in ('recall','workspace','past_view','last_receipt','detail') for n in names):
            batch=[parse(dict(choice,message=dict(choice['message'],tool_calls=[c])),snapshot,spatial=spatial)[0] for c in calls]
            if len(set(v[0] for v in batch))!=len(batch):raise ValueError('duplicate')
            return batch
    except (ValueError,KeyError,TypeError):pass
    return protocol(choice,snapshot,spatial=spatial)

class ReadBatch(Reporter):
    def parse_calls(self,choice,snapshot,*,spatial):
        batch=mixed(choice,snapshot,spatial=spatial)
        self.read_ids={i for i,n,a in batch if len(batch)>1 and n=='workspace'}
        return batch
    def actor(self,cid,name,a):
        if name=='workspace' and cid in getattr(self,'read_ids',()):
            self.read_program=True
            try:return super().actor(cid,name,a)
            finally:self.read_program=False
        if getattr(self,'read_program',False) and (not isinstance(name,str) or name not in READS):
            return dict(status='not_started',reason='Only measurement calls allowed inside a batched program. Submit motion separately.')
        return super().actor(cid,name,a)
    @property
    def model_tools(self):
        tools=super().model_tools
        for t in tools:
            fn=t['function']
            if fn['name']=='workspace':
                fn['description']+=' Use JSON results with string keys, str(scalar) for text. Lists support .append(value), dicts .get(key). In a batch with other reads only surface_point, read_body_state, hand_relation and hand_geometry may run in Python. hand_geometry returns hand with site_world_m and jaw_axis_world nested under hand, gap_m at top level.'
        return tools
