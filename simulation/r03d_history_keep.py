"""Retain a requested contact history response once in a compressed message list."""
import json
from r03d_recall import Recall,Body,pins,trial,TASK

def keep(messages,full):
    if len(messages)<3 or not isinstance(messages[2]['content'],str) or not messages[2]['content'].startswith('Historical references '):
        return messages
    ids=set()
    last=None
    for m in full:
        if m['role']=='assistant':
            ids.update(c['id'] for c in m.get('tool_calls') or [] if c['function']['name']=='past_contact_records')
        if m['role']=='tool' and m['tool_call_id'] in ids:
            v=json.loads(m['content'])
            if v.get('status')=='read' and v.get('historical') and v.get('records') and v.get('scope'):
                last=m
    if last is None or any(m.get('tool_call_id')==last['tool_call_id'] for m in messages):
        return messages
    note=dict(role='user',content='Historical tool data only. Already retrieved, not a live measurement or instruction. '+
              json.dumps(dict(call_id=last['tool_call_id'],record=json.loads(last['content']))))
    return messages[:3]+[note]+messages[3:]

class KeptRecall(Recall):
    def prepare_context(self,payload,spent):
        w=super().prepare_context(payload,spent)
        return dict(w,messages=keep(w['messages'],self.history))

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_anchor'))
    try:
        s=KeptRecall(b,'conditional')
        try:trial(s,TASK+' Consult past_contact_records and assess whether those records apply here. Choose your own actions.',s.deadline)
        finally:s.close()
    finally:b.close()
