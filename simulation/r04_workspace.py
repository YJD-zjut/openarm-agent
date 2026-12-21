"""Run-local retrieval of prior receipts, not a new dispatch channel."""
from copy import deepcopy
from r01_short import tool
from r04_route import Route


def composition_feedback(result):
    """An exception after dispatch cannot erase a completed child execution."""
    children=[deepcopy(c) for c in result.get('components',[]) if c.get('execution')]
    if not children:
        return result
    out=dict(result,executed_components=children)
    if result.get('output',{}).get('error') and result.get('status') in ('read','not_started'):
        out['status']='partial'
        out['reason']='composition stopped after child execution; see output.error and components'
    return out


def preview_scope(result):
    p=result.get('prediction')
    if not isinstance(p,dict) or not {'end','samples','expected','peak'}<=p.keys():
        return result
    complete=p['end'] is not None and p['samples']==p['expected']
    return dict(result,preview_scope=dict(
        complete=complete,checked_samples=p['samples'],expected_samples=p['expected'],
        endpoint='screened' if complete else 'not reached by this prediction',
        collision_scope='observed sampled geometry; unknown space and actual tracking remain unverified',
        execution='direct execution follows the goal controller, not necessarily the predicted joint path',
        available='direct move/execute_plan, inspect_plan, follow_plan routes, or a new agent-chosen goal remain available'))


class Workspace(Route):
    def __init__(self,*args,**kw):
        self.records=[]
        super().__init__(*args,**kw)

    @property
    def model_tools(self):
        tools=deepcopy(super().model_tools)
        for item in tools:
            f=item['function']
            if f['name']=='move':
                f['description']='Required: exactly one of yaw_world_rad and orientation. '+f['description']
            elif f['name']=='execute_plan':
                f['description']+=' This uses goal control, so actual arm motion can differ from sampled IK. follow_plan with ref and segments can follow intermediate poses from a complete path. Both remain subject to actual feedback and protection.'
            elif f['name']=='follow_plan':
                f['description']+=' segments divides a complete prediction into intermediate position AND orientation goals followed by OSC. rotation samples alternative attitude arcs for an empty-hand target with refreshed observation before the final leg. No guaranteed collision avoidance or convergence; choose your method and inspect feedback.'
            elif f['name']=='workspace':
                f['description']+=" Use dictionary literals, not dict(). Body data is nested in call('read_body_state')['body']."

        if not self.diagnostic:
            tools.append(tool('experience','Read historical execution receipts in this session. Omit index for catalogue. No approval or replay.',
                              dict(index=dict(type='integer',minimum=0)),[]))
        return tools

    def feedback(self,cid,result):
        result=super().feedback(cid,preview_scope(composition_feedback(result)))  # after contact/effect and scope enrichment
        if result.get('execution'):
            record={k:deepcopy(result.get(k)) for k in (
                'execution','status','reason','actual_steps','prior_snapshot','measured_time',
                'resolved','target_minus_actual_world_m','rotation_error_rad','physical_feedback')}
            if record['actual_steps'] is None:
                record['actual_steps']=(record['physical_feedback'] or {}).get('actual_steps')
            record.update(index=len(self.records),call=cid,run=self.arm.run.name,
                          evidence='execution receipt only; task outcome and current validity unknown',
                          source=self.source)
            self.records.append(record)
            self.event('memory_write',record=deepcopy(record))
        return result

    def actor(self,cid,name,a):
        if name!='experience' or self.diagnostic:return super().actor(cid,name,a)
        if not cid or cid in self.seen or self.unknown or self.log.inflight:
            raise RuntimeError('unconfirmed or duplicate')
        self.seen.add(cid)
        self.log.decide(self.log.obs,self.source,dict(name=name,args=a,call_id=cid,state_id=self.current()['id']))
        if a=={}:
            r=dict(status='read',catalogue=[{k:m[k] for k in ('index','execution','status','reason')} for m in self.records])
        elif type(a)==dict and set(a)=={'index'} and type(a['index'])==int and 0<=a['index']<len(self.records):
            r=dict(status='read',historical=deepcopy(self.records[a['index']]))
        else:r=dict(status='not_started',reason='unknown receipt index')
        self.event('memory_read',cid=cid,args=a,status=r['status'])
        return self.feedback(cid,r)
