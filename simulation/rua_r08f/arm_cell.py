"""OpenArm simulation binding of Panda's stream / Workspace front end.

The cell only sees JSON. The pulse reader, native command verifier, single
controller owner, feedback projection and execution quarantine remain Native's.
A program is a container, never a second physical action or a second writer.
"""
import base64
import json
from types import SimpleNamespace
from time import monotonic_ns
from functools import partial
from uuid import uuid4

from agent import spec
from backend import SCHEMA
from jsonschema import validate
from r04a_arguments import NotStarted, validate_call
from rua_r08m.foundation.native import Native
from .cell import Cell
from .stream import discard, unique
from .program_flow import checked_prefix, statement_source, verify_binding


EARLY=('流式提交。完整语句可在你继续写时立即执行，后文不能撤回已执行的动作。'
       '整段返回后才保存 key。')


def program_tool(early=False):
    return spec('workspace',
        '可选，写受限 Python。call("工具名", 参数=值) 返回对应原生工具结果字典；只可调当前其他工具，'
        '相同参数、真实回执、运动与安全权限。图像按子调用顺序在程序返回后展示。'
        '可用 if/for/range/enumerate、列表、字典、索引、get/append、keys/items/values、list/isinstance、算术、abs/min/max/sum/round/len；'
        '无 import/print。写入被拒、部分执行或保护会停下后续语句，已执行的动作保留。'
        'result 或末行表达式为输出；可选 key 保存该值，用 saved[key] 取历史值，不代表当前状态。'+(EARLY if early else ''),
        dict(code=dict(type='string'),key=dict(type='string')),['code'])


# Adapt how PyRUA-Lean describes the robot as a notebook. Native tools
# and stopping remain available, even when requesting a program-first policy.
NOTEBOOK=('本会话可以用 Python 操作机器人。首选 workspace(code)，也能直接使用任意单项工具或终答。'
          '每个工具在代码中都是 call("工具名", 参数=值)，参数取自下方同名工具定义。'
          '例如 result=call("get_robot_state")，每次返回原生字典。'
          '程序可以读取之前的 saved[key]，上次局部变量不保留。由你决定动作、如何组织及何时看图。 ')


# PyRUA-Lean coder_contract/coder_tools: one program surface and a body API.
# We keep the native termination, image results and JSON-only call interface.
CODER=('本会话通过 workspace 写 Python 或直接终答。所有单项工具在代码中以 '
       'call("工具名", 参数=值) 调用，返回原生字典。例如 result=call("get_robot_state")。'
       '可读 saved[key]，上次局部变量不保留。动作、如何组织、何时看图由你决定。 ')


def notebook_context(messages,tools):
    first,*other=messages
    if first['role']!='system' or not isinstance(first['content'],str):
        raise ValueError('expected system contract')
    methods='\n'.join(json.dumps(t['function'],ensure_ascii=False,separators=(',',':'),allow_nan=False)
                      for t in tools)
    intro='\n以下为可在 workspace 中通过 call 使用的全部原生工具定义，每行一项。\n'
    return [dict(first,content=first['content']+intro+methods),*other]


def interface(base,*,notebook=False,project_cells=False,early=False,coder=False):
    class ProgramPilot(base):
        # Exceptions after a handler was entered retain study.run's unknown
        # isolation. The orchestrator itself never goes through sim.call.
        writes=base.writes | {'workspace'}
        runtime_class=ArmCell
        indexed=project_cells
        duplex=early
        system=(CODER if coder else NOTEBOOK if notebook else '')+base.system

        def setup(self):
            cfg,tools,task,budget=super().setup()
            if coder:
                self.methods=tools
                return cfg,[program_tool(True)],task,budget
            return cfg,([program_tool(early),*tools] if notebook else [*tools,program_tool(early)]),task,budget

        def tools_for(self,sim,tools):
            # The wrapper has no physical fields. BoundClose and operation
            # identity annotations still apply to the complete method list.
            if coder and len(tools)==1 and tools[0]['function']['name']=='workspace':
                return tools
            return super().tools_for(sim,tools)

        def validate_arguments(self,sim,name,args,tools):
            if name=='workspace':
                # The envelope conveys no operation number. Each body RPC
                # independently validates after_operation against live state.
                return validate_call(name,args,tools,SCHEMA)
            return super().validate_arguments(sim,name,args,tools)
    return ProgramPilot


def snapshot_images(s,v,cameras):
    sid=v.get('snapshot_id')
    if not sid:
        return []
    if sid!=s.snap:
        raise ValueError('snapshot mismatch')
    # Same current state and bytes as study.run, captured *before* any
    # later statement can replace the snapshot. The cell gets no file I/O.
    out=[]
    for name in cameras:
        encoded=base64.b64encode((s.run/(sid+name+'.png')).read_bytes()).decode()
        out.extend([dict(type='text',text=name),dict(type='image_url',
                    image_url=dict(url='data:image/png;base64,'+encoded))])
    return out


class ArmCell(Native):
    def __init__(self,sim,actor,model,events):
        super().__init__(sim,actor,model,events)
        self.stream=SimpleNamespace(arm=SimpleNamespace(run=sim.run),saved={},event=self.emit,
            log=SimpleNamespace(inflight=False),deadline=float('inf'),readonly=False,
            unknown=False,output_alias=True,echo_value=True,data_inspection=True,pending_cell=None)
        self.envelopes={}
        self.vision=None
        if getattr(actor,'vision_window',False):
            from .vision_window import VisionWindow
            self.vision=VisionWindow()
        self.prefix=None
        self.meter=None
        if getattr(actor,'duplex',False):
            self.stream.admit=self.admit
            self.stream.reconcile=self.reconcile
            self.stream.used=getattr(model,'seen',set())

    def prepare(self,i,data,hist):
        if self.prefix is not None:
            raise RuntimeError('unreconciled live response')
        discard(self.stream)
        data=super().prepare(i,data,hist)
        if self.actor.indexed and self.window=='journal':
            from .cell_view import project
            data=dict(data,messages=project(data['messages'],self.receipts,
                      mode='receipts' if getattr(self.actor,'receipt_view',False) else 'index'))
        # self.primary still supplies the existing non-streaming read side.
        current_source=None
        verified=[] if getattr(self.actor,'table_window',False) else None
        self.offered=data['tools']
        self.tools=[t for t in data['tools'] if t['function']['name']!='workspace']
        if hasattr(self.actor,'methods'):
            self.tools=self.actor.methods
            native=self.actor.tools_for(self.sim,self.tools)
            if (self.vision is not None and self.window=='journal'
                    and {'review_snapshot','review_feedback','full_receipt'}<=
                    {t['function']['name'] for t in native}):
                from .vision_window import public_reader
                messages,record=self.vision.apply(data['messages'],self.receipts,public_reader(self.sim))
                data=dict(data,messages=messages)
                self.emit('vision_window',turn=i,**record)
                if getattr(self.actor,'task_window',False) and not (
                        self.sim.locked or self.owner.isolated or self.terminal):
                    if getattr(self.actor,'current_window',False):
                        current_source=messages
                    from .task_window import project as task_view
                    messages,keys=task_view(hist,messages,self.receipts,self.issued)
                    data=dict(data,messages=messages)
                    self.emit('task_window',turn=i,parents=keys)
                    if getattr(self.actor,'clearance_view',False):
                        from .clearance_view import project as probe_view
                        run=self.sim.run.name if getattr(self.actor,'event_window',False) else None
                        messages,keys=probe_view(hist,messages,self.receipts,self.issued,run=run,
                            measured=getattr(self.actor,'measured_window',False),
                            rolling=getattr(self.actor,'rolling_window',False),
                            linked=getattr(self.actor,'linked_window',False),row_errors=True,verified=verified)
                        data=dict(data,messages=messages)
                        self.emit('clearance_view',turn=i,parents=keys,row_errors=True)
            data=dict(data,messages=notebook_context(data['messages'],native))
        data=dict(data,stream=True)
        if current_source is not None:
            from .current_window import preflight
            data,record=preflight(data,current_source,self.vision,self.receipts,
                                   public_reader(self.sim),self.model.preflight)
            self.emit('current_window',turn=i,**record)
            if verified is not None:
                from .probe_table import preflight as pressure
                data,detail=pressure(self.sim.run.name,verified,data,
                        self.vision.manager.max_prompt_tokens,self.model.preflight)
                self.emit('table_window',turn=i,**detail)
        return data

    def infer(self,i,wire):
        if self.job or self.active or self.owner.busy or self.model.n!=i:
            raise RuntimeError('unsettled inference')
        self.stream.unknown=self.owner.isolated or self.sim.locked or bool(self.terminal)
        self.model.stream_session=self.stream
        try:
            r=super().infer(i,wire)
            if self.vision is not None and r.get('usage') and not r.get('error'):
                self.vision.prompt=r['usage']['prompt_tokens']
            return r
        finally:
            self.model.stream_session=None

    def decline(self,i,r,kind):
        # Never describe a malformed response with effects as "not dispatched".
        return self.prefix is None and super().decline(i,r,kind)

    def admit(self,i,cell,done,rid,frame,received_ns):
        if (cell.cid in self.actor.ids or cell.cid in self.owner.calls or self.pending
                or self.terminal or self.sim.locked or self.owner.isolated or self.owner.busy
                or self.active or self.job or self.future or cell.taken or cell.closed):
            return
        v=checked_prefix(cell)
        if v is None:
            return
        try:
            self.actor.validate_arguments(self.sim,'workspace',v,self.offered)
        except NotStarted:
            return
        while cell.pending and 'call' in cell.pending:
            # Live/visual/serial writes may require the same model slot. Keep
            # the full behavior of these modes by deferring just that RPC.
            if self.mode not in ('off','samples','end') and cell.pending['call'] in self.actor.writes:
                return
            if done.is_set():
                return
            if self.prefix is None:
                self.prefix=SimpleNamespace(turn=i,cell=cell,rid=rid,trail=[],images=[])
            b=self.prefix
            if b.turn!=i or b.cell is not cell or rid!=b.rid:
                raise RuntimeError('mixed prefix')
            meta=statement_source(cell,rid,frame,received_ns)
            call=partial(self.rpc,i,cell.cid,b.trail,b.images,live=meta)
            cell.resume(call,unwrap=True)

    def reconcile(self,i,calls,desc):
        b=self.prefix
        if b is None:
            return
        c=b.cell
        args=verify_binding(b,i,self.stream.pending_cell,calls,desc)
        self.actor.validate_arguments(self.sim,'workspace',args,self.offered)
        if not c.decoder.obj_closed or not c.decoder.code_closed or args['code']!=c.decoder.splitter.full_code:
            raise ValueError('incomplete committed cell')
        self.emit('prefix_sealed',turn=i,parent=c.cid,children=[v['id'] for v in b.trail])
        return True

    def progress(self):
        # Evidence only. Independent of control, exposures, and tool feedback.
        if self.meter is not None and self.active:
            from plan import fk
            s=self.sim
            x=self.active
            if s.ops and s.ops[-1]['operation_number']==x['operation'] and s.d.time>self.meter[-1][1]:
                xyz=fk(s.d)[:3,3].tolist()
                self.meter.append((monotonic_ns(),float(s.d.time),*xyz,float(s.d.qpos[16])))
        super().progress()

    def accept(self,i,msg):
        super().accept(i,msg)
        self.envelopes={x['id']:x['function']['arguments'] for x in msg.get('tool_calls') or []
                        if x['function']['name']=='workspace'}

    def close(self):
        if self.prefix is not None:
            b=self.prefix
            self.emit('prefix_unsettled',turn=b.turn,parent=b.cell.cid,no_resubmit=True,
                      children=[v['id'] for v in b.trail],isolated=self.owner.isolated)
        discard(self.stream)
        super().close()

    def invoke(self,i,cid,tool,args):
        if tool!='workspace':
            return super().invoke(i,cid,tool,args)
        if not isinstance(self.envelopes,dict) or cid not in self.envelopes:
            raise RuntimeError('missing or reused envelope')
        raw=self.envelopes.pop(cid)
        state=self.stream
        cell=state.pending_cell
        state.pending_cell=None
        try:
            try:
                if args!=json.loads(raw,object_pairs_hook=unique):
                    raise ValueError('changed arguments')
            except ValueError as err:
                if self.prefix is not None:
                    raise RuntimeError('changed committed envelope') from err
                return dict(status='not_started',dispatched=False,error=str(err))
            if self.prefix is not None and (cell is not self.prefix.cell or i!=self.prefix.turn):
                raise RuntimeError('lost committed prefix')
            if cell is None:
                # Multiple legitimate calls in one response have no live
                # speculative prefix. Use the same validated runner on seal.
                cell=Cell(cid,state.saved,state.deadline,self.emit,output_alias=True,echo_value=True,
                          data_inspection=state.data_inspection)
                cell.feed(raw)
            if cell.cid!=cid or json.loads(cell.arguments,object_pairs_hook=unique)!=args:
                raise ValueError('changed stream identity')
            return self.run_cell(i,cid,args,cell)
        finally:
            if cell is not None:
                cell.cancel()

    def rpc(self,i,cid,trail,images,name,params,*,live=None):
        s,actor=self.sim,self.actor
        if self.terminal or s.locked or self.owner.isolated or self.owner.busy:
            return dict(status='not_started',reason='unsettled')
        tools=actor.tools_for(s,self.tools)
        try:
            if not isinstance(name,str) or name=='workspace':
                raise NotStarted(dict(status='not_started',dispatched=False,error='not a native tool'))
            actor.validate_arguments(s,name,params,tools)
            validate(params,next(t['function']['parameters'] for t in tools
                              if t['function']['name']==name))
            if getattr(actor,'snapshot_wait',False):
                self.stream.idle_clock.check(name,params)
        except NotStarted as exc:
            self.emit('program_refused',parent=cid,tool=name,feedback=exc.feedback)
            return dict(status='not_started',tool=name,value=exc.feedback)
        key=uuid4().hex
        if key in actor.ids or key in self.owner.calls:
            raise RuntimeError('component identity collision')
        actor.ids.add(key)
        if live is not None:
            self.emit('prefix_admitted',turn=i,parent=cid,cid=key,**live)
        self.emit('program_component',turn=i,parent=cid,cid=key,tool=name,args=params)
        if live is not None and name in actor.writes and self.timeline:
            from plan import fk
            xyz=fk(s.d)[:3,3].tolist()
            self.meter=[(monotonic_ns(),float(s.d.time),*xyz,float(s.d.qpos[16]))]
        try:
            value=super().invoke(i,key,name,params,origin='program')
        finally:
            if self.meter is not None:
                meter,self.meter=self.meter,None
                with (s.run/f'{key}.encoders.json').open('x') as f:
                    json.dump(meter,f,allow_nan=False)
        if name=='get_robot_snapshot' and getattr(actor,'height_view',False):
            from .carried_height import attach
            value=attach(self,key,value)
        if name=='execute_grasp_attempt' and getattr(actor,'observed_sweep',False):
            from .observed_sweep import attach
            value=attach(self,key,value)
        if name=='place_on_support' and getattr(actor,'scene_history',False):
            from .scene_history import attach
            value=attach(self,key,value)
            if getattr(actor,'landing_options',False):
                from .landing_options import attach as options
                value=options(self,key,value)
            if getattr(actor,'surface_span',False):
                from .surface_span import attach as span
                value=span(self,key,value)
        views=actor.images_for(s,name,params,value)
        if name=='get_robot_snapshot':
            views.extend(snapshot_images(s,value,getattr(actor,'cameras',('d415','d435'))))
        images.extend(views)
        record=dict(id=key,tool=name,result=value,images=sum(v['type']=='image_url' for v in views))
        trail.append(record)
        if live is not None:
            self.emit('prefix_receipt',turn=i,parent=cid,component=record)
        # Query negatives are data. Interrupted or refused *writes* never
        # authorize a pending suffix. No decisions derive from sim truth.
        write=name in actor.writes
        blocked=(self.terminal or s.locked or self.owner.isolated or actor.unknown(value)
                 or value.get('partial') or value.get('halted')
                 or (write and (value.get('status')!='completed' or value.get('dispatched') is False)))
        return dict(status='stopped' if blocked else 'motion_completed' if write else 'read',
                    id=key,value=value)

    def run_cell(self,i,cid,args,cell):
        s,actor=self.sim,self.actor
        b=self.prefix
        trail,images=(b.trail,b.images) if b is not None else ([],[])
        rpc=partial(self.rpc,i,cid,trail,images)
        answer=cell.finish(cid,args,rpc,unwrap=True)
        if 'result' in answer and 'key' in args:
            self.stream.saved[args['key']]=answer['result']
        if answer.get('stop',{}).get('id'):
            # No second copy of an interrupted receipt or camera sequence.
            answer['stop'].pop('value',None)
        unknown=self.owner.isolated or any(actor.unknown(t['result']) for t in trail)
        halt=s.locked or any(t['result'].get('halted') for t in trail)
        status=('unknown' if unknown else 'stopped' if halt else
                'interrupted' if 'error' in answer and trail else
                'not_started' if 'error' in answer else 'program_returned')
        out=dict(status=status,components=trail,output=answer,halted=bool(halt),execution_unknown=unknown)
        self.issued[cid]=dict(tool='workspace',arguments=args)
        self.receipts[cid]=out
        self.prefix=None
        self.emit('program_return',turn=i,parent=cid,status=status,children=[t['id'] for t in trail])
        return dict(out,_feedback_images=images)
