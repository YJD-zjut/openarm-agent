"""Optional explicit read of existing Agent-created previews; no new prediction.

Summaries keep original identity and measured-source scope. They are not ranked,
promoted to instructions, revalidated, or injected into every model request.
"""
from copy import deepcopy
from r01_short import tool


def catalogue(records,snapshot):
    rows=[]
    for key,record in records.items():
        if record.get('ref')!=key:raise ValueError('preview reference mismatch')
        pred=record['prediction']
        rows.append(dict(ref=key,state_id=record['state'],snapshot_id=record['snapshot'],
            same_capture=bool(snapshot and snapshot.get('state_id')==record['state']
                              and snapshot.get('snapshot_id')==record['snapshot']),
            original_args=deepcopy(record['args']),
            sampled_prediction={k:deepcopy(pred[k])for k in
                ('current','end','peak','samples','expected','aperture','limits')if k in pred},
            execution_authorization=None,physical_result=None))
    return dict(status='read',previews=rows,
        source='Existing session preview records, produced by prior Agent requests.',
        scope='Historical sampled geometry only. Same capture is not a full execution binding check. No ranking, identity, grasp success, new measurement, motion permission or automatic revalidation.')


class CatalogueMixin:
    @property
    def model_tools(self):
        tools=super().model_tools
        if self.diagnostic:return tools
        return tools+[tool('plan_catalogue',
            'Optionally list your existing preview references, original goals and sampled geometry summaries. Historical estimates only; same capture does not authorize execution. inspect_plan(ref) and original checks remain available.',{},[])]

    def actor(self,cid,name,args):
        if name!='plan_catalogue' or self.diagnostic:return super().actor(cid,name,args)
        if not cid or cid in self.seen:raise ValueError('duplicate call')
        self.seen.add(cid)
        parent=getattr(self,'active_id',None)
        self.event('g2_intent',cid=cid,parent=parent,tool=name,args=args,source=self.source if not parent else 'delegated')
        self.event('plan_catalogue_request',call_id=cid,args=args,source=self.source)
        if args:
            result=dict(status='not_started',dispatched=False,reason='no arguments accepted')
        else:
            result=catalogue(self.plans,self.snapshot)
        self.event('plan_catalogue_result',call_id=cid,result=result)
        self.event('g2_result',cid=cid,parent=parent,status=result['status'],execution=None)
        return self.feedback(cid,result)
