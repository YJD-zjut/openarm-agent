"""Isolated Panda notebook built on the shared Cell, stream transport and Owner.

The notebook is a container, never a robot command. The original Panda actor,
sample validity, motion guard, history and controller remain authoritative.
"""
from functools import partial
from hashlib import sha256
import json
from time import monotonic,monotonic_ns
from types import SimpleNamespace as Item
from uuid import uuid4
from .program_flow import checked_prefix,statement_source,verify_binding
from .runtime import Owner
from .stream import unique


def envelope(v):
    return (type(v) is dict and set(v)=={'key','code'} and
            all(isinstance(x,str) for x in v.values()))


def catalogue(tools):
    table={v['function']['name']:v['function'] for v in tools}
    if len(table)!=len(tools) or 'workspace' not in table:
        raise ValueError('unbound notebook catalogue')
    return {k:v for k,v in table.items() if k!='workspace'}


def interface(payload,*,retain_cells=False,data_inspection=False):
    """Expose the actual method list, once. The old dual interface stays separate."""
    from r01_short import tool
    methods=catalogue(payload['tools'])
    original=next(x['function'] for x in payload['tools'] if x['function']['name']=='workspace')
    _,label,limits=original.get('description','').partition(' Sandbox CPU ')
    cell=tool('workspace',
        'Run a single restricted Python program. Give key first, then code. Complete statements '
        'can start immediately while you write. Later text cannot undo actions. '
        'call("method", keyword=value) returns the real result dict. All methods are listed below. '
        'Images arrive after the program. Motion invalidates views. A refusal, partial or unknown '
        'ends the program. Use result or the last expression. Read earlier results via saved[key] '
        'as history. No imports, attributes or print. Use literals, indexing, get/append, if, for, range, '
        'len, min, max, abs, sum, round, str(scalar), sqrt, sin, cos, atan2 and comprehensions.'+label+limits,
        dict(key=dict(type='string'),code=dict(type='string')),['key','code'])
    if retain_cells:
        cell['function']['description']+=(
            ' Between successfully sealed programs, finite JSON variables and saved["name"] '
            'persist as separate data copies. Explicit writes win over automatic saved[key]. '
            'result is per program. No state from a failed program. History is unverified.')
    if data_inspection:
        if not retain_cells:raise ValueError('persistent notebook required')
        f=cell['function']
        f['description']=f['description'].replace('str(scalar)','str(JSON data)')+(
            ' Use list(), dict keys()/items()/values(), dict comprehensions, and isinstance(x, dict) '
            'or other simple data types. A final simple assignment or saved["name"] assignment '
            'is displayed separately if you omit a result. A bare expression, result or out '
            'returns that value. Completed child receipts survive later code errors.')
    first,*rest=payload['messages']
    if first['role']!='system':
        raise ValueError('missing task contract')
    body='\n'.join(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False) for v in methods.values())
    first=dict(first,content=first['content']+
          '\nThis run uses the Python notebook. Send just one workspace call per response or finish '
          'in plain text. Use the following methods inside Python with call(), including individual '
          'actions or independent reads. Each method uses the current state when called.\n'+body)
    return dict(payload,messages=[first,*rest],tools=[cell]),methods


class Notebook:
    live_statements=False
    retain_cells=False
    data_inspection=False
    notebook_offered=False
    prefix=None
    pending_cell=None

    def __init__(self,*args,**kw):
        super().__init__(*args,**kw)
        self.used=set()
        if self.retain_cells:self.cell_variables={}
        if not hasattr(self,'program_frames'):
            self.program_frames=[]
        self.foundation=Owner(self.arm.run.name,self.event)

    def defer_physical_followup(self,turn,task):
        # Only after the model elects to finish the previous task. An
        # isolated body cannot start a second physical research assignment.
        if not (self.unknown or self.diagnostic):
            return False
        self.event('followup_deferred',after_turn=turn,task=task,
                   reason='previous physical execution isolated; no further writer',
                   delivered=False)
        return True

    def prepare_context(self,payload,spent):
        if self.prefix is not None:
            raise RuntimeError('unreconciled program prefix')
        self.notebook_offered=not (self.unknown or self.readonly or self.diagnostic)
        # Finish native context projection with all tools and evidence available.
        wire=super().prepare_context(payload,spent)
        if not self.notebook_offered:
            return wire
        from r01_v2_count import count
        from harness01.context import compact
        from r04b_window import room
        wire,self.methods=interface(wire,retain_cells=self.retain_cells,data_inspection=self.data_inspection)
        self.event('notebook_menu',live=self.live_statements,methods=list(self.methods),
            digest=sha256(json.dumps(self.methods,sort_keys=True).encode()).hexdigest())
        if getattr(self,'stable_directory',False):return self.place_index(wire)
        return dict(wire,max_tokens=room(count(dict(compact(wire),max_tokens=4096))))

    def parse_calls(self,choice,snapshot,*,spatial):
        if not self.notebook_offered:
            return super().parse_calls(choice,snapshot,spatial=spatial)
        from r01_a11 import validate_batch
        calls=choice['message']['tool_calls']
        try:
            parsed=validate_batch(choice,snapshot,spatial=spatial)
            if len(parsed)!=1 or parsed[0][1]!='workspace':
                raise ValueError('single workspace call required')
            v=json.loads(calls[0]['function']['arguments'],object_pairs_hook=unique)
            if not envelope(v) or v!=parsed[0][2]:
                raise ValueError('expected key and code strings')
        except (TypeError,ValueError,KeyError) as exc:
            if self.prefix is not None:
                raise RuntimeError('invalid tail after committed component') from exc
            ids=[x['id'] for x in calls]
            if (not ids or len(ids)!=len(set(ids)) or
                    not all(isinstance(i,str) and i and i not in self.seen for i in ids)):
                raise
            return [(i,'invalid_batch',dict(error=str(exc))) for i in ids]
        return parsed

    def _open(self,turn,cell,args,rid,early):
        cid=cell.cid
        if (not cid or cid in self.seen or cid in self.foundation.calls or self.foundation.busy
                or self.foundation.isolated or self.log.inflight or self.prefix is not None
                or self.unknown or self.readonly or self.diagnostic or self.current()['locked']):
            raise RuntimeError('unavailable notebook owner')
        self.seen.add(cid)
        snapshot=self.snapshot or {}
        entry={k:snapshot.get(k) for k in ('snapshot_id','state_id')}
        # Do not attribute unseen text to the acting agent.
        intent=dict(key=args['key'],code=''.join(cell.chunks) if early else args['code'])
        ref=self.log.decide(self.log.obs,self.source,dict(name='workspace',args=intent,
             call_id=cid,state_id=self.current()['id'],statement_prefix=early))
        self.event('program_open',turn=turn,parent=cid,decision=ref,early=early,entry=entry,
                   task=self.active_task_event,host_ns=monotonic_ns())
        self.prefix=Item(turn=turn,cell=cell,rid=rid,ref=ref,entry=entry,key=args['key'],
                         cid=cid,trail=[],replies=[],task=self.active_task_event,early=early,sealed=None)
        return self.prefix

    def _allowed(self,k):
        return (isinstance(k,str) and k in self.methods and k!='workspace' and
                any(x['function']['name']==k for x in self.model_tools))

    def _rpc(self,b,k,params,*,live=None):
        if not self._allowed(k):
            return dict(status='not_started',reason='unavailable method')
        if (self.prefix is not b or self.active_task_event!=b.task or self.unknown or self.readonly
                or self.diagnostic or self.log.inflight or self.current()['locked']
                or self.foundation.isolated or monotonic()+self.arm.wait_seconds>=self.deadline):
            return dict(status='not_started',reason='locked, changed task or deadline')
        child=uuid4().hex
        self.event('component',parent=b.ref,child=child,tool=k,args=params)
        self.event('notebook_rpc',turn=b.turn,parent=b.cid,child=child,tool=k,args=params,
                   live=live,host_ns=monotonic_ns(),state=self.current()['id'])
        # Every nested method goes back through the same Panda actor that
        # handles an individual call. Never inject a direct body command.
        before=getattr(self,'active_id',None)
        if before is not None:
            raise RuntimeError('nested notebook')
        self.active_id=b.cid
        try:
            reply=self.foundation.invoke(child,k,params,self.actor,origin='notebook',
                  snapshot=(self.snapshot or {}).get('snapshot_id'))
        finally:
            self.active_id=before
        b.trail.append(dict(call_id=child,tool=k,status=reply['status'],
              execution=reply.get('execution'),reason=reply.get('reason')))
        if self.data_inspection:
            b.replies.append((child,reply))
        if reply.get('transport')=='staged':
            b.trail[-1]['transport']=reply['components']
        if k=='observe' and reply['status']=='read':
            from r01_short import view
            self.program_frames.append(view(self))
        if getattr(self,'extra',None):
            self.program_frames.append(self.extra)
            self.extra=None
        return reply

    def admit(self,turn,cell,done,rid,frame,received_ns):
        if (not self.notebook_offered or not self.live_statements or rid in self.used or
                self.foundation.busy or self.foundation.isolated or self.diagnostic or
                self.readonly or self.unknown or self.log.inflight or cell.closed or cell.taken):
            return
        args=checked_prefix(cell)
        if not envelope(args):
            return
        while cell.pending and 'call' in cell.pending:
            # Optional side-model review shares the local inference slot.
            if (done.is_set() or getattr(self,'pending_review',None) or
                    self.current()['locked'] or not self._allowed(cell.pending['call'])):
                return
            b=self.prefix or self._open(turn,cell,args,rid,True)
            if b.cell is not cell or turn!=b.turn or rid!=b.rid or args['key']!=b.key:
                raise RuntimeError('mixed program prefix')
            meta=statement_source(cell,rid,frame,received_ns)
            cell.resume(partial(self._rpc,b,live=meta))
            if self.unknown or self.readonly or self.log.inflight or self.foundation.isolated:
                return

    def reconcile(self,turn,calls,desc):
        rid=desc['response_id']
        if rid in self.used:
            raise ValueError('reused response')
        self.used.add(rid)
        self.cell_turn=turn
        self.cell_response=rid
        b=self.prefix
        if b is None:
            return False
        args=verify_binding(b,turn,self.pending_cell,calls,desc)
        if (len(calls)!=1 or calls[0].get('type')!='function' or not envelope(args)
                or args['key']!=b.key or not b.cell.decoder.obj_closed or not b.cell.decoder.code_closed
                or args['code']!=b.cell.decoder.splitter.full_code):
            raise ValueError('unbound tail after program prefix')
        b.sealed=args
        self.event('prefix_sealed',turn=turn,parent=b.cid,children=[v['call_id'] for v in b.trail],
                   host_ns=monotonic_ns())
        return True

    def _commit_data(self,b,result):
        """Commit data, never a child interpreter or a command, once after sealing."""
        if not self.retain_cells:
            self.saved[b.key]=result['result']
            return [b.key]
        changes=b.cell.changes
        if (not isinstance(changes,dict) or set(changes)!={'saved','variables','not_persisted'}
                or not all(isinstance(changes[k],dict) for k in ('saved','variables'))
                or not isinstance(changes['not_persisted'],list)):
            result['state_error']=(changes or {}).get('error','invalid session state')
            self.event('cell_state_discarded',parent=b.cid,turn=b.turn,error=result['state_error'])
            return []
        writes={b.key:result['result'],**changes['saved']}
        variables=changes['variables']
        skipped=changes['not_persisted']
        # The process has no other RPC. Keep assignment data in local evidence
        # and only write names to the agent's ordinary receipt.
        state=dict(saved=writes,variables=variables,not_persisted=skipped)
        digest=sha256(json.dumps(state,allow_nan=False).encode()).hexdigest()
        self.event('cell_state',parent=b.cid,turn=b.turn,changes=state,digest=digest,
                   task=b.task,scope='unverified historical data only')
        for name in skipped:self.cell_variables.pop(name,None)
        self.cell_variables.update(variables)
        self.saved.update(writes)
        result['stored']=dict(saved=list(writes),variables=list(variables))
        if skipped:result['not_persisted']=skipped
        return list(writes)

    def accept_cell(self,cid,args):
        cell=self.pending_cell
        if (cell is None or cell.cid!=cid or cell.closed or cell.taken or not envelope(args)
                or json.loads(cell.arguments,object_pairs_hook=unique)!=args):
            raise ValueError('unbound notebook')
        b=self.prefix or self._open(self.cell_turn,cell,args,self.cell_response,False)
        if (b.cid!=cid or cell is not b.cell or b.key!=args['key'] or
                b.rid!=self.cell_response or b.early and b.sealed!=args):
            raise ValueError('unreconciled cell')
        result=cell.finish(cid,args,partial(self._rpc,b))
        written=[]
        last=result.get('stop',{})
        status=last.get('status','read')
        if self.unknown:
            status='unknown'
        elif self.current()['locked'] and status=='read':
            status='interrupted'
        elif 'error' in result and status in ('read','not_started') and any(
                p.get('execution') for item in b.trail for p in item.get('transport',[])):
            status='partial'
        elif 'error' in result and not last and not b.trail:
            status='not_started'
        if ('result' in result and not self.unknown and (not self.retain_cells or
                (status=='read' and not last and 'error' not in result and not self.log.inflight
                 and not self.foundation.isolated and self.active_task_event==b.task))):
            written=self._commit_data(b,result)
        if self.data_inspection:
            from .notebook_display import display
            display(b,result,self.saved,self.cell_variables,written)
        self.event('program_closed',turn=b.turn,parent=cid,early=b.early,host_ns=monotonic_ns(),
                   children=[v['call_id'] for v in b.trail],error=result.get('error'))
        self.prefix=None
        r=self.feedback(cid,dict(status=status,components=b.trail,output=result,
                      body=None if self.unknown else self.current()))
        if getattr(self,'asset_sources',False):
            from rua_r05.asset_access import remember_write
            if not hasattr(self,'asset_writers'):
                self.asset_writers={}
            for key in written:
                record=dict(r,output=dict(result=self.saved[key])) if self.retain_cells else r
                remember_write(self.asset_writers,self.saved,key,cid,b.entry,record)
        return r
