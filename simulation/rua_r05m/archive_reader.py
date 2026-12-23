"""Isolated archive-only evidence diagnostic; cannot instantiate or command a robot."""
import copy,hashlib,json,os,time
from pathlib import Path
from types import SimpleNamespace
from jsonschema import validate
from rua_r05m.window_review_check import restore
from rua_r05m.views_trial import build_client
from rua_r05m.window_pixels import WindowReview,collect
from rua_r04b.review import SnapshotArchive
from rua_r05m.evidence import embodied
from deploy.monitor.open_worker import PROFILE

ALLOWED=frozenset({'observation_window','snapshot_catalog','review_snapshot','embodied_evidence'})
SYSTEM=('你正在独立分析一份已经结束的OpenArm仿真实验观测档案。所有工具仅查询原始历史记录，'
        '没有在线相机或物理执行接口，不会恢复原Agent或派发动作。采样可能稀疏、遮挡或不完整。'
        '自行决定是否查询及查询哪些证据；原图和索引不同，未获得证据时保留未知。'
        '使用记录中的相机、身份和仿真时间说明依据，不推测未采样区间的精确变化时刻。')
TASK='请依据已有观测档案，判断最初蓝色方块在仿真第1至5秒期间的外观。说明实际证据及不确定性。'

class ArchiveReader:
    def __init__(self,root):
        self.root=Path(root).resolve(strict=True)
        event=json.loads((self.root/'events.json').read_text());assert event['termination']=='stop'
        self.cut=float(event['sim_s']);self.policy=WindowReview('change')
        _,api,_,_=self.policy.setup();self.tools=[copy.deepcopy(t) for t in api if t['function']['name'] in ALLOWED]
        assert {t['function']['name'] for t in self.tools}==ALLOWED
        self.sim=restore(self.root);self.sim.d=SimpleNamespace(time=self.cut)
        self.sim.ops=json.loads((self.root/'operations.json').read_text())
    def call(self,name,args):
        if name not in ALLOWED:return dict(error='archive_read_only_tool_unavailable',executed=False,dispatch_authorization=None),[]
        spec=next(t['function'] for t in self.tools if t['function']['name']==name)
        validate(args,spec['parameters'])
        if name=='observation_window':result=collect(self.policy,self.sim,**args)
        elif name=='embodied_evidence':result=embodied(self.sim,**args)
        else:result=SnapshotArchive.call(self.policy,self.sim,name,args,None)
        images=result.pop('_images',[])
        return result,images


def run(tag,root,port,deployment):
    out=Path(os.environ['R04_OUTPUT']);provider=ArchiveReader(root)
    model=build_client(tag,int(port),deployment,str(out/'requests'))
    messages=[dict(role='system',content=SYSTEM),dict(role='user',content=TASK)]
    (out/'protocol.json').write_text(json.dumps(dict(tag=tag,archive_run=provider.root.name,archive_cut_sim_s=provider.cut,system=SYSTEM,task=TASK,tools=provider.tools,source='existing historical archive only; no live state',model_calls_at_registration=0,physical_integrations=0),ensure_ascii=False,indent=2))
    turn=0;usage=0;calls=[];termination=None
    while True:
        wire=dict(model='qwen4',profile=PROFILE,temperature=0,reasoning_effort='low',messages=messages,tools=provider.tools)
        (out/f'{turn}.request.json').write_text(json.dumps(wire,ensure_ascii=False,allow_nan=False))
        reply=model(wire);(out/f'{turn}.response.json').write_text(json.dumps(reply,ensure_ascii=False,allow_nan=False))
        if reply.get('error') or reply.get('delivery')!='reply_received':termination=dict(reason='model_or_delivery_error',reply=reply);break
        usage+=reply['usage']['total_tokens'];message=reply['choices'][0]['message'];messages.append(message)
        selected=message.get('tool_calls',[])
        if not selected:termination=dict(reason='autonomous_stop',answer=message.get('content'));break
        pictures=[]
        for call in selected:
            name=call['function']['name'];args=json.loads(call['function']['arguments'])
            try:result,images=provider.call(name,args)
            except Exception as exc:
                from jsonschema.exceptions import ValidationError
                if not isinstance(exc,(ValidationError,ValueError,KeyError,TypeError)):raise
                result,images=dict(error=type(exc).__name__+': '+str(exc)[:200],executed=False,dispatch_authorization=None),[]
            calls.append(dict(turn=turn,call_id=call['id'],name=name,args=args,result=result,image_parts=len(images)))
            messages.append(dict(role='tool',tool_call_id=call['id'],content=json.dumps(result,ensure_ascii=False,allow_nan=False)))
            if images:pictures.append(dict(role='user',content=images))
        messages.extend(pictures);turn+=1
    (out/'history.json').write_text(json.dumps(messages,ensure_ascii=False,allow_nan=False))
    (out/'events.json').write_text(json.dumps(dict(tag=tag,archive_run=provider.root.name,termination=termination,requests=turn+1,known_tokens=usage,calls=calls,ended_ns=time.time_ns(),physical_integrations=0,task_actions=0,scope='Focused archive analysis. Does not repair original A12, demonstrate online continuity or prove independent robot operation.'),ensure_ascii=False,indent=2))

if __name__=='__main__':
    import sys
    run(*sys.argv[1:])
