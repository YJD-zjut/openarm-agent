"""Offline audit: list MCP schemas without camera/robot I/O; summarize sealed traces.
Run with adapter venv and PYTHONPATH=integrations/codex_openarm_mcp/src.
No live endpoints, motion, credentials or original session context are accessed.
"""
import argparse, asyncio, collections, hashlib, json
from pathlib import Path
from types import SimpleNamespace


TOOL_NOTES = {
'get_adapter_status':('适配器状态、加载源码hash；不读取机器人','无','robot.get_adapter_status/server.py','无','与capabilities部分重叠；不能证明驱动可用','通用','两轮实际调用'),
'get_adapter_capabilities':('已注册工具和允许/禁止能力；不保证执行器在线','无','tools/skills.py/server.py','无','能力声明需与armed和工具Schema同时解释','通用','失败轮实际调用'),
'get_camera_image':('单相机RGB ImageContent + revision/时间戳','可用Bridge或缓存帧','ObservationTools/BridgeReader/SnapshotStore','可选snapshot_id','snapshot是其双相机超集；主动单相机观察有效','通用','注册；本两轮未直接调用'),
'get_camera_depth':('深度资源链接/尺寸/变换/时间戳；不是文本深度数组','深度帧有效','ObservationTools.read_resource','可选snapshot_id','不提供独立通用ROI几何求解','通用','成功轮2次实际调用'),
'get_camera_intrinsics':('内参和历史外参来源；不宣称当前标定有效','相机元数据','ObservationTools','可选snapshot_id','读取内参不等于坐标变换工具','通用','注册；本两轮未直接调用'),
'get_robot_state':('Bridge关节状态、配对FK/夹爪证据（若enricher启用）','Bridge有效反馈或缓存','ObservationTools/StateEvidence','可选snapshot_id/camera_name','缓存不是执行时实时核验；snapshot同时携带状态','通用读取','注册；本两轮未直接调用'),
'get_robot_snapshot':('双相机当前RGB、depth资源、状态、decision_evidence；full可含历史图像','Bridge或选定缓存','ObservationTools/DecisionEvidence/SnapshotStore','可选snapshot_id/reference_bundle_id','detail默认full，指令要求decision；不自动移动相机','通用观测；红块证据专用','两轮各4次'),
'get_available_skills':('阶段/StageEvidence/task_context/每项技能Schema；可选proposal校验','已有Snapshot；模型提供task_goal+相机可见性时绑定上下文','SkillReader/preload_graph/StageEvidence','snapshot可省；task_goal/视觉判断属于Agent','能力描述同时承担任务阶段门控；图查询可更新视觉上下文','仅当前抓取阶段的生产投影','失败3次/成功5次'),
'validate_skill_proposal':('原图和参数校验；不执行','当前图状态及参数','SkillReader/grasp_admission','state_version/source/revisions可推导','可由get_available_skills.proposal原子代替；保留诊断用途','仅已暴露技能','注册；本两轮未调用'),
'get_replay_observation':('封存历史RGB-D，明确replay','固定case_id及--replay','ReplayReader','历史case选择','实验launcher未启用--replay，故本次运行不可发现；不可准备真机','离线历史读取','非本轮真机可调用工具'),
'prepare_grasp_preview':('red_cube ROI几何/候选/来源/双相机独立比较；不运动','当前ROI/策略/可用深度与明确标定模式','GraspPreview/object_grasp/grasp_frames','snapshot可省；preview_id仍由Agent引用','原auto错误要求未使用的顶层bbox；已局部修复；仅red_cube profile','抓取专用几何；不能任意物体ROI分析','两轮实际调用，存在参数和外参模式失败'),
'check_grasp_plan':('私有三段诊断规划报告；不授权执行','preview+candidate和私有planner在线','GraspPreview.check/isolated_plan_scope','preview_id/candidate_id','与生产prepare不同；可不可用但生产仍可用','诊断抓取','注册；本两轮未调用'),
'prepare_skill_execution':('新bundle/证据路径或具体拒绝；不发运动，可更新scene','真实阶段/反馈/ROI证据/准入；armed允许scene准备','SkillPreparation/runner/task_preparation/continuation','snapshot/revisions/parent可推导；preview显式或由candidate前缀推导','观察位仍有任务可见性依赖；本地脚本初始化无该要求；不能任意TCP','6个固定生产技能；退让有2模式','失败轮4次；连续入口内部也调用'),
'execute_skill':('受保护执行回执+新双图/当前阶段/独立验证证据','新有效bundle/armed/claim/状态碰撞控制核验','SkillExecution/runner/guarded worker','bundle可省略仅最近同skill已准备包','基础粒度是完整技能，非通用末端/开闭爪；消费包不可重放','固定技能','失败轮2次；连续任务内部成功执行四阶段'),
'execute_grasp_attempt':('持久异步attempt身份；完成结果/已完成阶段/决策原因/最新图像','Approach到Lift之一且真实阶段匹配；current评估+preview','AttemptJobs/run_attempt/prepare+execute/review_transition','Agent必须32hex attempt_id；启动阶段；preview_id；物理判断显式','本地四阶段有限序列；不是通用任务程序；错误原被顶层泛化（已修复）','抓取复合技能','失败3次/成功7次提交；Grasp→Lift自动推进有真机证据'),
'get_grasp_attempt_status':('running/持久最终结果/unknown禁止重放；有界等待0..120s默认60','真实已提交attempt_id','AttemptJobs.wait/status','必须精确32hex ID','查询不发运动；客户端取消查询不取消任务；owner丢失不会自动恢复执行','仅抓取attempt查询','失败3次/成功8次；一次ID抄写错误')}


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n')


async def inventory(out):
    from openarm_mcp.server import create_server
    from openarm_mcp.observation_tools import ObservationTools
    # list_tools only; none of these stand-ins can perform I/O.
    server=create_server(ObservationTools(reader=object()),skill_reader=object(),
        replay_reader=object(),grasp_preview=object(),skill_execution=SimpleNamespace(armed=False))
    tools=(await server.get_request_handler('tools/list').handler(None,None)).tools
    rows=[]
    for t in tools:
        row={'name':t.name,'description':t.description,'input_schema':t.input_schema,
             'annotations':t.annotations.model_dump(mode='json') if t.annotations else None}
        row.update(dict(zip(('actual_output','preconditions','dependencies','agent_state_fields',
            'overlap_or_workflow_limits','non_grasp_scope','real_robot_evidence'),TOOL_NOTES[t.name])))
        rows.append(row)
    dump(out/'TOOL_INVENTORY.json',{'scope':'Actual tools/list with all optional components, execution disarmed; no I/O. Experiment launcher omits --replay, thus get_replay_observation absent live.',
        'all_components_count':len(rows),'experiment_launcher_count':15,'tools':rows})



def trace(trial):
    calls_path=trial/'tool_calls/calls.json';calls=json.loads(calls_path.read_text())
    usage=[];wrappers=[];texts=[];image_hashes=[];text_base64_hits=0;compactions=[]
    events=trial/'agent_trace/codex_events.sanitized.jsonl'
    for line in events.open():
        event=json.loads(line);p=event['payload']
        if event['type']=='token_usage_record':usage.append({'timestamp':event['timestamp'],'response_id':p.get('response_id'),'model':p.get('model'),**p['usage']})
        if p.get('type')=='context_compacted':compactions.append(event['timestamp'])
        if p.get('type')=='custom_tool_call':wrappers.append(p.get('input',''))
        if p.get('type')=='custom_tool_call_output':
            for block in p.get('output',[]) if isinstance(p.get('output'),list) else []:
                if block.get('type')=='input_text':
                    text=block.get('text','');texts.append(text)
                    text_base64_hits+=int('data:image/' in text or '"base64"' in text)
                if block.get('type')=='input_image':image_hashes.append(hashlib.sha256(block.get('image_url','').encode()).hexdigest())
    totals={k:sum(u.get(k,0) for u in usage) for k in ('input_tokens','cached_input_tokens','output_tokens','reasoning_output_tokens')}
    totals['uncached_input_tokens']=totals['input_tokens']-totals['cached_input_tokens']
    errors=[]
    def walk(value,path=''):
        if isinstance(value,dict):
            for k,v in value.items():
                if k in ('failure_type','failure_reason','error','blockers') and v:yield {'path':path+k,'value':v}
                yield from walk(v,path+k+'.')
        elif isinstance(value,list):
            for i,v in enumerate(value):yield from walk(v,path+str(i)+'.')
    rows=[]
    for i,c in enumerate(calls,1):
        duration=c.get('duration') or {};r=c.get('result') or {}
        rows.append({'call':i,'timestamp':c.get('timestamp'),'tool':c['tool'],
            'elapsed_s':duration.get('secs',0)+duration.get('nanos',0)/1e9,
            'result_serialized_utf8_bytes':len(json.dumps(r,ensure_ascii=False).encode()),
            'snapshot_id':c.get('arguments',{}).get('snapshot_id'),
            'findings':list(walk(r))})
    counts=collections.Counter(image_hashes)
    return {'trial':trial.name,'source_calls_sha256':hashlib.sha256(calls_path.read_bytes()).hexdigest(),
        'mcp_calls':len(calls),'tools':dict(collections.Counter(c['tool'] for c in calls)),
        'usage_events':len(usage),'tokens':totals,'per_response_usage':usage,
        'input_tokens_min':min(u['input_tokens'] for u in usage),'input_tokens_max':max(u['input_tokens'] for u in usage),
        'first_response_input_tokens':usage[0]['input_tokens'],
        'custom_wrapper_calls':len(wrappers),'custom_output_text_bytes':sum(len(t.encode()) for t in texts),
        'text_blocks_with_image_base64_marker':text_base64_hits,
        'image_blocks':len(image_hashes),'unique_encoded_images':len(counts),
        'repeated_image_blocks':sum(n-1 for n in counts.values()),
        'compaction_events_in_sanitized_trace':compactions,
        'limits':['Byte counts are not token attribution. Image hashes measure identical encodings, not semantic redundancy.',
                  'Sanitized task traces omit system/developer/schema messages; actual API input composition and image token costs unavailable.',
                  'token_usage_record counted once; event_msg token_count is a duplicate representation, not another request.',
                  'Missing compaction events in filtered trace do not establish absence in full session.'],
        'calls':rows}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--raw-session',type=Path,help='Optional local original session; export ONLY structural byte/count metadata.')
    args=parser.parse_args();out=Path(__file__).resolve().parent
    asyncio.run(inventory(out))
    dump(out/'evidence/TRACE_AUDIT.json',{'data_commit':'634d0325b47e59baa2eddf6d5d763b9f75de8d60',
        'trials':[trace(args.archive/'grasp'/n) for n in ('v241_grasp_20261210','v241_grasp_002_20261210')]})
    if args.raw_session:
        structure={'scope':'Original session structural sizes only, not token attribution; no instruction text or identity exported.',
                   'tool_groups':[],'model_output_text_bytes':0,'text_blocks_with_data_image_marker':0,
                   'model_image_blocks':0,'compaction_record_count':0}
        images=[]
        for line in args.raw_session.open():
            event=json.loads(line);p=event.get('payload',{})
            if event['type']=='session_meta':
                structure['base_instructions_utf8_bytes']=len(json.dumps(p.get('base_instructions'),ensure_ascii=False).encode())
            if p.get('type')=='additional_tools':
                structure['tool_groups']=[{'name':t.get('name'),'serialized_utf8_bytes':len(json.dumps(t,ensure_ascii=False).encode())} for t in p['tools']]
            if event['type']=='compacted' or p.get('type')=='context_compacted':structure['compaction_record_count']+=1
            if p.get('type') in ('custom_tool_call_output','function_call_output') and isinstance(p.get('output'),list):
                for block in p['output']:
                    if block.get('type')=='input_text':
                        text=block.get('text','');structure['model_output_text_bytes']+=len(text.encode())
                        structure['text_blocks_with_data_image_marker']+=int('data:image/' in text)
                    if block.get('type')=='input_image':images.append(hashlib.sha256(block.get('image_url','').encode()).hexdigest())
        structure.update(model_image_blocks=len(images),unique_encoded_images=len(set(images)),
                         repeated_image_blocks=len(images)-len(set(images)))
        dump(out/'evidence/SESSION_STRUCTURE.json',structure)

if __name__=='__main__':main()
