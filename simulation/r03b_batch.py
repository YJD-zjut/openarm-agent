"""Pure historical reads on a frozen history. No motion capability change."""
from r03b_keep import Kept,copy,json,run,sys,autonomous
from r01_a11 import validate_batch

def parse(choice,snapshot,*,spatial):
    calls=choice['message'].get('tool_calls') or []
    if len(calls)<2 or not all(c.get('function',{}).get('name')in ('recall','last_receipt','past_view') for c in calls):
        return validate_batch(choice,snapshot,spatial=spatial)
    batch=[]
    for call in calls:
        one=dict(choice,message=dict(choice['message'],tool_calls=[call]))
        (item,)=validate_batch(one,snapshot,spatial=spatial)
        batch.append(item)
    if len({v[0] for v in batch})!=len(batch):raise ValueError('duplicate call')
    return batch

def paired(history,i):
    # trial emits all tool messages first, then one tile per successful detail.
    start=i-1
    while start>=0 and history[start]['role']=='tool':start-=1
    if start<0 or history[start]['role']!='assistant':return
    calls=history[start].get('tool_calls') or []
    n=start+1+len(calls)
    if not start<i<n:return
    # New C batches label the tile by receipt id, including mixed historical reads.
    if history[i].get('tool_call_id') and calls[i-start-1]['function']['name']=='detail':
        for m in history[n:]:
            if m['role']!='user':break
            parts=m.get('content')
            if isinstance(parts,list) and parts[0].get('text','').startswith('Detail receipt '+history[i]['tool_call_id']+' '):
                if calls[i-start-1]['id']!=history[i]['tool_call_id']:raise ValueError('unbound receipt')
                return copy.deepcopy(m)
    for j,call in enumerate(calls,start+1):
        msg=history[j]
        if msg.get('tool_call_id')!=call['id']:raise ValueError('unbound receipt')
        if call['function']['name']=='detail' and json.loads(msg['content']).get('status')=='read':
            if i==j:
                m=history[n]
                if m['role']!='user' or len(m['content'])!=1 or m['content'][0]['type']!='image_url':
                    raise ValueError('unbound tile')
                return copy.deepcopy(m)
            n+=1

class Batch(Kept):
    parse_calls=staticmethod(parse)
    def actor(self,cid,name,a):
        r=super().actor(cid,name,a)
        if name=='recall' and r['status']=='read':
            i=a['index']
            self.extra=paired(self.history,i)
            if self.extra:
                self.extra['content'].insert(0,dict(type='text',text='Historical tile for record '+str(i)))
        return r

if __name__=='__main__':run(autonomous,4102,sys.argv[1],Batch)
