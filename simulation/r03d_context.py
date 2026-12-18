"""D-S03: retain measured surface evidence inside the existing history index."""
import json

def retain(note, history, active):
    prefix, sep, data = note.partition('record. ')
    if not sep or not prefix.startswith('Historical references '):
        return note
    refs, end = json.JSONDecoder().raw_decode(data)
    seen = {}
    for row in refs:
        m = history[row['index']]
        if m['role'] != 'tool':
            continue
        v = json.loads(m['content'])
        q = v.get('query')
        if v.get('status') != 'read' or not isinstance(q, dict) or 'world_m' not in v:
            continue
        sid = q.get('snapshot_id')
        if not sid or not v.get('state_id') or not all(k in q for k in ('camera','x','y')):
            continue
        fact = {k:v[k] for k in ('state_id','measured_sim_s','world_m','valid_3x3','edge_or_missing','depth_span_m','quality') if k in v}
        fact['query'] = q
        fact['same_capture'] = bool(active and active.get('snapshot_id') == sid and active.get('state_id') == v['state_id'])
        key = json.dumps(fact,sort_keys=True,allow_nan=False)
        if key in seen:
            row['identical_measurement_index'] = seen[key]
        else:
            row['measured_surface_only_not_center'] = fact
            seen[key] = row['index']
    return prefix+sep+json.dumps(refs)+data[end:]

def session_type():
    from r03c_delegate import Delegate, Body, pins, autonomous
    class Retained(Delegate):
        def prepare_context(self, payload, spent):
            w = super().prepare_context(payload,spent)
            ms = w['messages']
            if len(ms)>2 and isinstance(ms[2].get('content'),str):
                ms[2] = dict(ms[2],content=retain(ms[2]['content'],self.history,self.snapshot))
            return w
    return Retained

if __name__ == "__main__":
    from r03c_delegate import Body, pins, autonomous
    Retained=session_type()
    pins()
    b=Body(dict(fixture14=3502,initial=0,r02_hand=True,r03=True,r02_family='root6'))
    try:
        s=Retained(b,'conditional')
        try:autonomous(s)
        finally:s.close()
    finally:b.close()
