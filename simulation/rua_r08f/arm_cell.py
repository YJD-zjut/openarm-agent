"""OpenArm simulation binding of Panda's sealed stream / Workspace front end.

The cell only sees JSON. The pulse reader, native command verifier, single
controller owner, feedback projection and execution quarantine remain Native's.
A program is a container, never a second physical action or a second writer.
"""
import base64
import json
from types import SimpleNamespace
from uuid import uuid4

from agent import spec
from backend import SCHEMA
from jsonschema import validate
from r04a_arguments import NotStarted, validate_call
from rua_r08m.foundation.native import Native
from .cell import Cell
from .stream import discard


def program_tool():
    return spec('workspace',
        '可选，写受限 Python。call("工具名", 参数=值) 返回对应原生工具结果字典；只可调当前其他工具，'
        '相同参数、真实回执、运动与安全权限。图像按子调用顺序在程序返回后展示。'
        '可用 if/for/range、列表、字典、索引、get/append、算术、abs/min/max/sum/round/len；'
        '无 import/print。写入被拒、部分执行或保护会停下后续语句，已执行的动作保留。'
        'result 或末行表达式为输出；可选 key 保存该值，用 saved[key] 取历史值，不代表当前状态。',
        dict(code=dict(type='string'),key=dict(type='string')),['code'])


# Adapt how PyRUA-Lean describes the robot as a notebook. Native tools
# and stopping remain available, even when requesting a program-first policy.
NOTEBOOK=('本会话可以用 Python 操作机器人。首选 workspace(code)，也能直接使用任意单项工具或终答。'
          '每个工具在代码中都是 call("工具名", 参数=值)，参数取自下方同名工具定义。'
          '例如 result=call("get_robot_state")，每次返回原生字典。'
          '程序可以读取之前的 saved[key]，上次局部变量不保留。由你决定动作、如何组织及何时看图。 ')


def interface(base,*,notebook=False,project_cells=False):
    class ProgramPilot(base):
        # Exceptions after a handler was entered retain study.run's unknown
        # isolation. The orchestrator itself never goes through sim.call.
        writes=base.writes | {'workspace'}
        runtime_class=ArmCell
        indexed=project_cells
        system=(NOTEBOOK if notebook else '')+base.system

        def setup(self):
            cfg,tools,task,budget=super().setup()
            return cfg,([program_tool(),*tools] if notebook else [*tools,program_tool()]),task,budget

        def validate_arguments(self,sim,name,args,tools):
            if name=='workspace':
                # The envelope conveys no operation number. Each body RPC
                # independently validates after_operation against live state.
                return validate_call(name,args,tools,SCHEMA)
            return super().validate_arguments(sim,name,args,tools)
    return ProgramPilot


def unique(items):
    row=dict(items)
    if len(row)!=len(items):
        raise ValueError('ambiguous duplicate JSON member')
    return row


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
            unknown=False,output_alias=True,echo_value=True,pending_cell=None)
        self.envelopes={}

    def prepare(self,i,data,hist):
        discard(self.stream)
        data=super().prepare(i,data,hist)
        if self.actor.indexed and self.window=='journal':
            from .cell_view import project
            data=dict(data,messages=project(data['messages'],self.receipts))
        # self.primary still supplies the existing non-streaming read side.
        self.tools=[t for t in data['tools'] if t['function']['name']!='workspace']
        return dict(data,stream=True)

    def infer(self,i,wire):
        if self.job or self.active or self.owner.busy or self.model.n!=i:
            raise RuntimeError('unsettled inference')
        self.stream.unknown=self.owner.isolated or self.sim.locked or bool(self.terminal)
        self.model.stream_session=self.stream
        try:
            return super().infer(i,wire)
        finally:
            self.model.stream_session=None

    def accept(self,i,msg):
        super().accept(i,msg)
        self.envelopes={x['id']:x['function']['arguments'] for x in msg.get('tool_calls') or []
                        if x['function']['name']=='workspace'}

    def close(self):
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
                return dict(status='not_started',dispatched=False,error=str(err))
            if cell is None:
                # Multiple legitimate calls in one response have no live
                # speculative prefix. Use the same validated runner on seal.
                cell=Cell(cid,state.saved,state.deadline,self.emit,output_alias=True,echo_value=True)
                cell.feed(raw)
            if cell.cid!=cid or json.loads(cell.arguments,object_pairs_hook=unique)!=args:
                raise ValueError('changed stream identity')
            return self.run_cell(i,cid,args,cell)
        finally:
            if cell is not None:
                cell.cancel()

    def run_cell(self,i,cid,args,cell):
        s,actor=self.sim,self.actor
        trail,images=[],[]
        def rpc(name,params):
            if self.terminal or s.locked or self.owner.isolated or self.owner.busy:
                return dict(status='not_started',reason='unsettled')
            tools=actor.tools_for(s,self.tools)
            try:
                if not isinstance(name,str) or name=='workspace':
                    raise NotStarted(dict(status='not_started',dispatched=False,error='not a native tool'))
                actor.validate_arguments(s,name,params,tools)
                validate(params,next(t['function']['parameters'] for t in tools
                                  if t['function']['name']==name))
            except NotStarted as exc:
                self.emit('program_refused',parent=cid,tool=name,feedback=exc.feedback)
                return dict(status='not_started',tool=name,value=exc.feedback)
            key=uuid4().hex
            if key in actor.ids or key in self.owner.calls:
                raise RuntimeError('component identity collision')
            actor.ids.add(key)
            self.emit('program_component',turn=i,parent=cid,cid=key,tool=name,args=params)
            value=super(ArmCell,self).invoke(i,key,name,params,origin='program')
            views=actor.images_for(s,name,params,value)
            if name=='get_robot_snapshot':
                views.extend(snapshot_images(s,value,getattr(actor,'cameras',('d415','d435'))))
            images.extend(views)
            record=dict(id=key,tool=name,result=value,images=sum(v['type']=='image_url' for v in views))
            trail.append(record)
            # Query negatives are data. Interrupted or refused *writes* never
            # authorize a pending suffix. No decisions derive from sim truth.
            write=name in actor.writes
            blocked=(self.terminal or s.locked or self.owner.isolated or actor.unknown(value)
                     or value.get('partial') or value.get('halted')
                     or (write and (value.get('status')!='completed' or value.get('dispatched') is False)))
            return dict(status='stopped' if blocked else 'motion_completed' if write else 'read',
                        id=key,value=value)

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
        self.emit('program_return',turn=i,parent=cid,status=status,children=[t['id'] for t in trail])
        return dict(out,_feedback_images=images)
