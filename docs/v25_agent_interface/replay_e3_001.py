#!/usr/bin/env python3
"""Replay only recorded E3 graph/tool contracts; no robot reader or motion call."""
import argparse,asyncio,json,sys
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'integrations/codex_openarm_mcp/src'),str(ROOT/'external/openarm_agent')]
from mcp import types
from openarm_mcp.snapshot_store import SnapshotStore
from openarm_mcp.observation_tools import ObservationTools
from openarm_mcp.skill_reader import SkillReader
from openarm_mcp.server import create_server

async def replay(calls,output):
    saved=json.loads(calls.read_text())
    snapshot=next(c['structured_result'] for c in saved if c['tool']=='get_robot_snapshot')
    original=next(c for c in saved if c['tool']=='get_available_skills')
    store=SnapshotStore();sid=store.put(snapshot['frames'],decision_evidence=snapshot.get('decision_evidence'))
    def no_hardware(*args,**kwargs):raise AssertionError('Offline replay must not read hardware or execute an action')
    obs=ObservationTools(reader=SimpleNamespace(read=no_hardware),store=store)
    stage=SimpleNamespace(current=lambda *args:original['structured_result']['stage_evidence'])
    reader=SkillReader(store,stage_evidence=stage)
    action=SimpleNamespace(armed=False,call=no_hardware)
    server=create_server(obs,reader,skill_execution=SimpleNamespace(armed=False),robot_actions=action)
    args={**original['arguments'],'snapshot_id':sid}
    handler=server.get_request_handler('tools/call').handler
    result=await handler(None,types.CallToolRequestParams(name='get_available_skills',arguments=args))
    if result.is_error:raise RuntimeError(result.structured_content)
    after=result.structured_content
    tools=await server.get_request_handler('tools/list').handler(None,None)
    output.mkdir(parents=True,exist_ok=True)
    (output/'catalog_before.json').write_text(json.dumps(original['structured_result'],ensure_ascii=False,indent=2))
    (output/'catalog_after.json').write_text(json.dumps(after,ensure_ascii=False,indent=2))
    (output/'tools_list.json').write_text(tools.model_dump_json(indent=2))
    summary={'scope':'recorded E3 evidence, no action dispatch or hardware query',
        'physical_phase_before':original['structured_result']['physical_phase'],
        'physical_phase_after':after['physical_phase'],
        'graph_admitted_before':[s['name'] for s in original['structured_result']['skills'] if s['graph_admitted']],
        'graph_admitted_after':[s['name'] for s in after['skills'] if s['graph_admitted']],
        'independent_actions':after['independent_actions'],'execution_authorized':after['execution_authorized'],
        'action_schema_has_allOf':any('allOf' in t.input_schema for t in tools.tools if t.name=='execute_robot_action'),
        'motion_commands':0,'semantic_replay_only_not_model_behavior_prediction':True}
    assert summary['physical_phase_before']==summary['physical_phase_after']
    assert summary['graph_admitted_before']==summary['graph_admitted_after']
    assert not summary['execution_authorized'] and not summary['action_schema_has_allOf']
    (output/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--calls',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    asyncio.run(replay(a.calls,a.output))
